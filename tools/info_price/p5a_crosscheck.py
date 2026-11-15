# -*- coding: utf-8 -*-
"""P5-a 候选校验（替代回图的可机检替代）：把取到的单位与「同名称+同规格」在其他期的单位比对。"""
import csv, os, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
from gate_units import unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
pool = defaultdict(Counter)
for r in con.execute("""select name,ifnull(spec,'') spec,unit from info_price
                        where ifnull(unit,'')<>''"""):
    ok, un, _ = unit_ok(r["unit"])
    if ok:
        pool[(r["name"].strip(), r["spec"].strip())][un] += 1
con.close()

recs = [r for r in csv.DictReader(open(os.path.join(GATE, "p5a_candidates.csv"), encoding="utf-8-sig"))]
got = [r for r in recs if r["判定"] == "候选"]
same = diff = noref = 0
diff_rows = []
for r in got:
    ok, un, _ = unit_ok(r["取到"])
    cand = pool.get((r["名称"].strip(), ""), Counter())   # 规格列未带出，先按名称比
    if not cand:
        noref += 1
        continue
    top = cand.most_common(1)[0][0]
    if un == top:
        same += 1
    else:
        diff += 1
        diff_rows.append((r["页"], r["名称"][:14], r["取到"], top))
print("候选 %d 行：同名称跨期单位一致 %d、不一致 %d、无参照 %d → 一致率（按可比）%.1f%%"
      % (len(got), same, diff, noref, 100.0 * same / max(1, same + diff)))
print("\n不一致样例 8 条：")
for x in diff_rows[:8]:
    print("   p%-4s %-14s 取到%-5r 跨期众数%-5r" % x)
print("\n取到单位分布：", dict(Counter(r["取到"] for r in got)))
