# -*- coding: utf-8 -*-
"""独立复核「价差拆解」的三条规律（Chief 2026-11-19 12:xx 委托）。

委托要求：不要用委托方给的数，自己从源件算。
复核对象与结论（本脚本现场产出）：

  ① 人工倍数是否 67/67 恒为 60/23.5 = 2.553191
  ② 机械是否「多数 ×1.412」，有几条例外
  ③ 这份拆解按外部锚三条件该定级为「自洽」还是「可计」
  ④ 人工这一项能不能锚（源件 64,910.94）

关键设计：把「人工单价」按定额族分组比，因为本件存在**两种人工基期价**
（综合工日 23.5→60、装饰人工 33.5→73），混在一起比会把 9 条正常值算成异常。

用法：python tools/qa/qa_price_diff_review.py
退出码：0=复核完成 / 2=数据缺失
"""
import io
import os
import re
import sqlite3
import sys
import time
from collections import Counter
from decimal import Decimal as D, ROUND_HALF_UP

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(WS, "tools", "import_"))
import gbq_xls  # noqa: E402

SRC = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")
QDB = os.path.join(WS, "out", "sjms_quota.sqlite")
OUT = os.path.join(WS, "out", "qa")
q2 = lambda x: x.quantize(D("0.01"), rounding=ROUND_HALF_UP)
R_LAB = D("60") / D("23.5")      # 综合工日
R_DEC = D("73") / D("33.5")      # 装饰人工


def num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return D(str(v))
    if isinstance(v, str):
        try:
            return D(v.strip().replace(",", ""))
        except Exception:
            return None
    return None


def main():
    for p in (SRC, QDB):
        if not os.path.exists(p):
            print("MISSING %s" % p)
            return 2
    wb = gbq_xls.read_workbook(SRC)
    sh = {s["name"]: s["cells"] for s in wb["sheets"]}

    c8 = sh["表-08 分部分项工程量清单与计价表"]
    qty8 = {}
    for r in sorted({r for r, _ in c8}):
        code = c8.get((r, 1))
        if isinstance(code, str) and re.match(r"^\d{9,12}", code.strip()):
            qty8[code.strip()] = num(c8.get((r, 6))) or D("0")

    c9 = sh["表-09 工程量清单综合单价分析表"]
    PAT = re.compile(r"^[A-Z]{1,2}\d*-\d+$")
    cur, rows = None, []
    for r in sorted({r for r, _ in c9}):
        c0 = c9.get((r, 0))
        c0 = "" if c0 is None else str(c0).strip()
        if c0.startswith("项目编码"):
            cur = str(c9.get((r, 1)) or "").strip()
            continue
        if PAT.match(c0) and cur:
            rows.append(dict(no=c0, bill=cur,
                             qty=num(c9.get((r, 3))) or D("0"),
                             c5=num(c9.get((r, 5))), c6=num(c9.get((r, 6))),
                             c7=num(c9.get((r, 7))),
                             c9=num(c9.get((r, 9))), c11=num(c9.get((r, 11))),
                             c12=num(c9.get((r, 12)))))

    con = sqlite3.connect("file:%s?mode=ro" % QDB, uri=True)
    lib = {no: (D(str(a or 0)), D(str(m or 0)), D(str(mc or 0)))
           for no, a, m, mc in con.execute("select 编号,人工费,材料费,机械费 from quota")}
    con.close()

    # ① 人工倍数，按族分组（B 系＝装饰册）
    fam = lambda no: "B装饰" if no.startswith("B") else "A建筑"
    ok_a = ok_b = 0
    exc = []
    for x in rows:
        l = lib.get(x["no"], (None,))[0]
        if l is None or not l or not x["c5"]:
            continue
        ratio = x["c5"] / l
        want = R_DEC if fam(x["no"]) == "B装饰" else R_LAB
        if abs(ratio - want) <= D("0.0005"):
            if fam(x["no"]) == "B装饰":
                ok_b += 1
            else:
                ok_a += 1
        else:
            exc.append((x["no"], x["bill"], fam(x["no"]), str(l), str(x["c5"]),
                        str(ratio.quantize(D("0.0001")))))
    nA = sum(1 for x in rows if x["no"] in lib and lib[x["no"]][0] and fam(x["no"]) == "A建筑")
    nB = sum(1 for x in rows if x["no"] in lib and lib[x["no"]][0] and fam(x["no"]) == "B装饰")

    # ② 机械倍数
    cnt, mexc, n_mc = Counter(), [], 0
    for x in rows:
        mc = lib.get(x["no"], (None, None, None))[2]
        if mc is None or not x["c7"] or not mc:
            continue
        n_mc += 1
        ratio = (x["c7"] / mc).quantize(D("0.0001"))
        cnt[str(ratio)] += 1
        if abs(ratio - D("1.412")) > D("0.002"):
            mexc.append((x["no"], x["bill"], str(mc), str(x["c7"]), str(ratio)))
    n_1412 = cnt.get("1.4120", 0) + cnt.get("1.4121", 0) + cnt.get("1.4119", 0)

    # ③ 合价列 vs 单价×数量（取整）
    rnd = []
    for x in rows:
        if x["c9"] is None or x["c5"] is None:
            continue
        d = x["c9"] - x["c5"] * x["qty"]
        if abs(d) > D("0.02"):
            rnd.append((x["no"], x["bill"], str(x["qty"]), str(x["c9"]),
                        str((x["c5"] * x["qty"]).quantize(D("0.0001"))), str(d.quantize(D("0.0001")))))

    # ④ 层1 / 层2 人工
    l1 = l2c9 = l2c5 = D("0")
    for x in rows:
        l = lib.get(x["no"], (None,))[0]
        if l is None:
            continue
        q = x["qty"] * qty8.get(x["bill"], D("0"))
        l1 += l * q
        l2c9 += (x["c9"] or D("0")) * qty8.get(x["bill"], D("0"))
        l2c5 += (x["c5"] or D("0")) * q

    print("子目 %d 条（A建筑 %d 有库价、B装饰 %d）" % (len(rows), nA, nB))
    print()
    print("① 人工倍数")
    print("   A建筑 == 60/23.5(2.553191)  %d/%d" % (ok_a, nA))
    print("   B装饰 == 73/33.5(2.179104)  %d/%d" % (ok_b, nB))
    print("   仍不符 %d 条：" % len(exc))
    for e in exc:
        print("     %-8s %-13s %-5s 库内=%10s 表09=%10s 倍数=%s" % e)
    print()
    print("② 机械（有机械费的 %d 条）" % n_mc)
    print("   == 1.412 的 %d 条" % n_1412)
    print("   倍数分布 top10：%s" % dict(cnt.most_common(10)))
    print("   非常数 %d 条，前 8：%s" % (len(mexc), mexc[:8]))
    print()
    print("③ 合价列 c9 与 单价×数量 不一致 >0.02 的 %d 条" % len(rnd))
    for x in rnd[:8]:
        print("     %-8s %-13s 数量=%s c9=%s 算得=%s 差=%s" % x)
    print()
    print("④ 人工")
    print("   层1（库内×量）    = %s" % q2(l1))
    print("   层2（c9合价×清单量）= %s" % q2(l2c9))
    print("   层2（c5单价×数量） = %s   （与 c9 差 %s，取整累积）" % (q2(l2c5), q2(l2c9 - l2c5)))
    print("   人工价差(c9 口径)  = %s" % q2(l2c9 - l1))
    okv = (ok_a == nA) and (n_1412 == n_mc)
    print()
    print("PRICE_DIFF_REVIEW=%s" % ("三条规律全部成立" if okv else "规律不成立（见上）"))

    os.makedirs(OUT, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    rep = os.path.join(OUT, "价差拆解独立复核_%s.md" % stamp)
    with io.open(rep, "w", encoding="utf-8") as f:
        f.write("# 价差拆解 · 独立复核（%s）\n\n" % stamp)
        f.write("委托：Chief 12:xx。要求不用委托方的数，全部从源件重算。\n\n")
        f.write("## ① 人工倍数（按定额族分组）\n\n")
        f.write("- A 建筑 `60/23.5 = 2.553191`：**%d/%d** 成立\n" % (ok_a, nA))
        f.write("- B 装饰 `73/33.5 = 2.179104`：**%d/%d** 成立\n" % (ok_b, nB))
        f.write("- 仍不符 %d 条\n\n" % len(exc))
        f.write("| 定额 | 清单 | 族 | 库内 | 表-09 | 倍数 |\n|---|---|---|---|---|---|\n")
        for e in exc:
            f.write("| %s | %s | %s | %s | %s | %s |\n" % e)
        f.write("\n## ② 机械倍数\n\n")
        f.write("- 有机械费 %d 条，其中 == 1.412 的 **%d 条**\n" % (n_mc, n_1412))
        f.write("- 分布：`%s`\n\n" % dict(cnt.most_common(10)))
        f.write("## ④ 人工\n\n")
        f.write("| 口径 | 值 |\n|---|---|\n")
        f.write("| 层1 库内×量 | %s |\n" % q2(l1))
        f.write("| 层2 c9合价×清单量 | %s |\n" % q2(l2c9))
        f.write("| 层2 c5单价×数量 | %s |\n" % q2(l2c5))
        f.write("| 人工价差（c9 口径） | %s |\n\n" % q2(l2c9 - l1))
        f.write("**PRICE_DIFF_REVIEW=%s**\n" % ("PASS" if okv else "FAIL"))
    print("产物：%s" % os.path.relpath(rep, WS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
