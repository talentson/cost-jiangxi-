# -*- coding: utf-8 -*-
"""13 本审核书「表-04 工程总造价自相矛盾」逐本核查。

判据：重算 = 一 分部分项 + 措施项目合计 + 规费 + 税金；与表-04「工程总造价」比。
若差 != 0，再看差额是否等于「简易计税 3% × 某基数」（口径混排特征）。
输出 out\\real\\表04_总造价自相矛盾_逐本核查.csv
"""
import os
import csv
import sqlite3
from decimal import Decimal

ROOT = r"D:\dsh\计价软件"
DB = os.path.join(ROOT, "out", "gld_derived.sqlite")
OUT = os.path.join(ROOT, "out", "real", "表04_总造价自相矛盾_逐本核查.csv")

con = sqlite3.connect(DB)
c = con.cursor()

roads = [r[0] for r in c.execute("SELECT DISTINCT road FROM real_road_check ORDER BY road")]


def num(v):
    return None if v is None else Decimal(str(v)).quantize(Decimal("0.01"))


rows = []
for road in roads:
    fee = {}
    for seq, name, amt in c.execute(
            "SELECT seq,name,amount FROM real_fee_summary WHERE road=? ORDER BY page", (road,)):
        fee.setdefault(name.strip(), amt)

    tax = {}
    for name, base, rate, amt in c.execute(
            "SELECT name,base_value,rate,amount FROM real_fee_tax WHERE road=?", (road,)):
        tax.setdefault(name.strip(), (base, rate, amt))

    A = num(fee.get("分部分项工程量清单计价合计"))
    B = num(fee.get("措施项目合计"))
    C = num(fee.get("规费"))
    D = num(fee.get("税金"))
    E = num(fee.get("工程总造价"))
    S = sum(x for x in (A, B, C, D) if x is not None) if None not in (A, B, C, D) else None
    diff = (E - S) if (E is not None and S is not None) else None
    base13, rate13, amt13 = tax.get("税金", (None, None, None))
    base13 = num(base13); rate13 = num(rate13); amt13 = num(amt13)
    # 判据：税金 = 税基 × 费率；税基 = A+B+C
    tax_ok = (base13 is not None and rate13 is not None and amt13 is not None
              and (base13 * rate13 / 100 - amt13).copy_abs() <= Decimal("0.02"))
    base_ok = (base13 is not None and A is not None and B is not None and C is not None
               and (A + B + C - base13).copy_abs() <= Decimal("0.02"))
    # 差额是否 = 3% × 某数（简易计税混排特征）
    rate3 = None
    base3 = None
    if diff is not None and diff != 0:
        base3 = (diff / Decimal("0.03")).quantize(Decimal("0.01"))
        rate3 = Decimal("0.03")
    rows.append({
        "road": road,
        "A_分部分项": A, "B_措施": B, "C_规费": C, "D_税金": D,
        "S_四项合计": S, "E_表04总造价": E, "diff_E_minus_S": diff,
        "税基13": base13, "税率13": rate13, "税金核对": "OK" if tax_ok else "不符",
        "税基=A+B+C": "OK" if base_ok else "不符",
        "差额÷3%": base3 if rate3 else "",
    })

with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    cols = ["road", "A_分部分项", "B_措施", "C_规费", "D_税金", "S_四项合计",
            "E_表04总造价", "diff_E_minus_S", "税基13", "税率13", "税金核对",
            "税基=A+B+C", "差额÷3%"]
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    for r in rows:
        w.writerow(r)

print("路 | A分部分项 | B措施 | C规费 | D税金 | S四项 | E总造价 | 差 | 税金核对 | 税基核对 | 差额/3%")
bad = []
for r in rows:
    if r["diff_E_minus_S"] not in (None, Decimal("0.00")):
        bad.append(r)
    print("%-6s | %12s | %10s | %9s | %10s | %12s | %12s | %10s | %-3s | %-3s | %s" % (
        r["road"], r["A_分部分项"], r["B_措施"], r["C_规费"], r["D_税金"],
        r["S_四项合计"], r["E_表04总造价"], r["diff_E_minus_S"],
        r["税金核对"], r["税基=A+B+C"], r["差额÷3%"]))

print("")
print("13 本中「总造价 ≠ 四项合计」的本数:", len(bad))
for r in bad:
    print("   ", r["road"], "差", r["diff_E_minus_S"], " 差额÷3% =", r["差额÷3%"],
          " 税基13", r["税基13"])
print("税金核对不符:", [r["road"] for r in rows if r["税金核对"] != "OK"])
print("税基=A+B+C 不符:", [r["road"] for r in rows if r["税基=A+B+C"] != "OK"])
print("输出:", OUT)
con.close()
