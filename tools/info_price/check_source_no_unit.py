# -*- coding: utf-8 -*-
"""按页统计单位覆盖率，判断「单位空」是源表无单位列还是解析漏读。

输出：涉及页的单位覆盖率（非空单位行 / 该页全部行），并对 H3_UNIT_MISSING 行给出归类建议。
"""
import sqlite3
import sys
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()

rows = list(cur.execute("""
select page, count(*), sum(case when coalesce(unit,'')<>'' then 1 else 0 end)
from info_price where issue='2021-06' group by page order by page"""))
cov = {p: (n, u, u / n) for p, n, u in rows}

hard = list(cur.execute("""
select page, seq, name, spec, unit from info_price
where issue='2021-06' and usable=0 and hard_error like '%H3_UNIT_MISSING%'"""))

print("单位空行所在页 → 该页单位覆盖率（非空/总行数）")
byp = defaultdict(list)
for r in hard:
    byp[r[0]].append(r)
zero_pages, low_pages, ok_pages = [], [], []
for p in sorted(byp):
    n, u, ratio = cov.get(p, (0, 0, 0))
    tag = "本页无单位列?" if ratio < 0.05 else ("低覆盖" if ratio < 0.5 else "有单位列")
    print(f"  p{p:<4} 空单位行 {len(byp[p]):>3} | 本页行 {n:>4} 有单位 {u:>4} 覆盖 {ratio*100:6.1f}%  → {tag}")
    (zero_pages if ratio < 0.05 else low_pages if ratio < 0.5 else ok_pages).append(p)

print("\n汇总：")
print("  覆盖<5%（判 SOURCE_NO_UNIT 候选页）:", zero_pages,
      "行数", sum(len(byp[p]) for p in zero_pages))
print("  5%–50%（低覆盖，需回图）:", low_pages,
      "行数", sum(len(byp[p]) for p in low_pages))
print("  >50%（有单位列，属漏读）:", ok_pages,
      "行数", sum(len(byp[p]) for p in ok_pages))
con.close()
