# -*- coding: utf-8 -*-
"""按 period 年份分组，与 issue 前缀分组对照，找出差异行。"""
import sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
cur = c.cursor()
print("== 按 period 年份 ==")
for y in ("2021", "2023", "2024", "2025", "2026"):
    w = "period like '%s-%%'" % y
    n = cur.execute("select count(*) from info_price where " + w).fetchone()[0]
    h = cur.execute("select count(*) from info_price where " + w + " and ifnull(hard_error,'')<>''").fetchone()[0]
    print("%-5s 行 %7d  hard %6d  %.3f%%" % (y, n, h, 100.0 * h / n if n else 0))

print("\n== issue 前缀 ≠ period 年份 的期次 ==")
for r in cur.execute("""select issue, period, count(*) c from info_price
                        group by issue, period
                        having substr(issue,1,4)<>substr(period,1,4) order by issue"""):
    print("  %-30s period=%-8s 行 %d" % (r["issue"][:30], r["period"], r["c"]))
c.close()
