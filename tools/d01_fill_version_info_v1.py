# -*- coding: utf-8 -*-
"""D-01：按 QA 补源表给 13 本 project.db 的 version_info.v1 补 gf/tax，并逐本闭合校验。

判据：v1_total =（a 分部分项 + m 措施 + o 其他 + gf 规费 + tax 税金）× 0.945
要求：13 本逐本差 ≤0.02（0.00），total 不变。
产物：out\\qa\\D01_落库复核.md（逐本明细 + 汇总）
"""
import os
import csv
import glob
import sqlite3
from decimal import Decimal

ROOT = r"D:\dsh\计价软件"
CSV = os.path.join(ROOT, "out", "qa", "补源_version_info_v1_20261111.csv")
PROJ = os.path.join(ROOT, "out", "projects", "real")
MD = os.path.join(ROOT, "out", "qa", "D01_落库复核.md")
Q = Decimal("0.01")


def d(v):
    if v is None or v == "":
        return Decimal("0")
    return Decimal(str(v)).quantize(Q)


rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
print("补源表:", len(rows), "行")

res = []
for r in rows:
    road = r["road"].strip()
    db = os.path.join(PROJ, "白改黑-" + road, "project.db")
    if not os.path.isfile(db):
        res.append({"road": road, "状态": "缺库", "库": db})
        continue
    gf = d(r["v1_规费"])
    tax = d(r["v1_税金"])
    con = sqlite3.connect(db)
    c = con.cursor()
    old = c.execute("SELECT a, m, o, gf, tax, total FROM version_info WHERE ver='v1'").fetchone()
    if old is None:
        res.append({"road": road, "状态": "无 v1 行"})
        con.close()
        continue
    a, m, o, old_gf, old_tax, total = old
    # 与 CSV 交叉核对 a/m/o
    csv_a, csv_m, csv_o = d(r["v1_分部分项"]), d(r["v1_措施"]), d(r["v1_其他"])
    a_ok = d(a) == csv_a
    m_ok = d(m) == csv_m
    o_ok = d(o) == csv_o
    c.execute("UPDATE version_info SET gf=?, tax=? WHERE ver='v1'", (float(gf), float(tax)))
    con.commit()
    a2, m2, o2, gf2, tax2, total2 = c.execute(
        "SELECT a, m, o, gf, tax, total FROM version_info WHERE ver='v1'").fetchone()
    con.close()
    calc = ((d(a2) + d(m2) + d(o2) + d(gf2) + d(tax2)) * Decimal("0.945")).quantize(Q)
    diff = (calc - d(total2)).quantize(Q)
    res.append({"road": road, "a": d(a2), "m": d(m2), "o": d(o2), "gf": d(gf2), "tax": d(tax2),
                "total": d(total2), "复算": calc, "差额": diff,
                "状态": "闭合" if abs(diff) <= Decimal("0.02") else "不闭合",
                "a/m/o 与补源表一致": a_ok and m_ok and o_ok,
                "total 未变": d(total2) == d(total),
                "原 gf/tax": "%s/%s" % (old_gf, old_tax)})

ok = sum(1 for r in res if r.get("状态") == "闭合")
print("")
print("路名   | a | m | o | gf | tax | total | 复算 | 差 | 状态")
for r in res:
    if "a" not in r:
        print("%-6s | !! %s" % (r["road"], r["状态"]))
        continue
    print("%-6s | %s | %s | %s | %s | %s | %s | %s | %s | %s"
          % (r["road"], r["a"], r["m"], r["o"], r["gf"], r["tax"], r["total"],
             r["复算"], r["差额"], r["状态"]))
print("")
print("闭合 %d / %d；不闭合 %d" % (ok, len(res), len(res) - ok))
print("total 全部未变:", all(r.get("total 未变") for r in res if "a" in r))
print("a/m/o 与补源表全部一致:", all(r.get("a/m/o 与补源表一致") for r in res if "a" in r))

L = ["# D-01 落库复核：version_info.v1 补 gf/tax\n",
     "补源表：`out\\qa\\补源_version_info_v1_20261111.csv`（13 行）  ",
     "判据：`total =（a 分部分项 + m 措施 + o 其他 + gf 规费 + tax 税金）× 0.945`\n",
     "| 路名 | a | m | o | gf | tax | total | 复算 | 差 | 状态 |", "|---|---|---|---|---|---|---|---|---|---|"]
for r in res:
    if "a" not in r:
        L.append("| %s | - | - | - | - | - | - | - | - | %s |" % (r["road"], r["状态"]))
        continue
    L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | **%s** |"
             % (r["road"], r["a"], r["m"], r["o"], r["gf"], r["tax"], r["total"],
                r["复算"], r["差额"], r["状态"]))
L += ["", "- 闭合 **%d/%d**；不闭合 **%d**；" % (ok, len(res), len(res) - ok),
      "- `total` 全部未变：%s；" % all(r.get("total 未变") for r in res if "a" in r),
      "- a/m/o 与补源表逐本一致：%s。" % all(r.get("a/m/o 与补源表一致") for r in res if "a" in r),
      "- 写法：只 `UPDATE version_info SET gf=?, tax=? WHERE ver='v1'`，不动 total、不动其他版本。",
      "- 复现：`python tools\\d01_fill_version_info_v1.py`"]
open(MD, "w", encoding="utf-8", newline="").write("\n".join(L) + "\n")
print("报告:", MD)
raise SystemExit(0 if ok == len(res) else 1)
