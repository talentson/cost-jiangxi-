# -*- coding: utf-8 -*-
"""列出 2021-06 硬错误行所在页与行键，供补 OCR 用。"""
import sqlite3
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
rows = list(cur.execute("""
select page, seq, name, spec, unit, price, hard_error, suspect_reason
from info_price where issue='2021-06' and usable=0
  and (hard_error like '%H1_%' or hard_error like '%H2_%' or hard_error like '%H3_%')
order by page, seq"""))
print("硬错误行", len(rows))
pages = Counter(r[0] for r in rows)
print("涉及页数", len(pages))
print("页清单:", ",".join(str(p) for p in sorted(pages)))
print("\n每页行数：", dict(sorted(pages.items())))
print("\n样例前 10 行：")
for r in rows[:10]:
    print("   ", r)
con.close()
