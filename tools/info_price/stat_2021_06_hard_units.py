# -*- coding: utf-8 -*-
"""2021-06 硬错误行按「单位原值」分布，判断多少是白名单缺口、多少要重 OCR。"""
import sqlite3
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
rows = list(cur.execute("""
select unit, price, hard_error from info_price
where issue='2021-06' and usable=0
  and (hard_error like '%H1_%' or hard_error like '%H2_%' or hard_error like '%H3_%')"""))
con.close()
print("硬错误行", len(rows))
print("\n按单位原值分组：")
for u, n in Counter((r[0] or "(空)") for r in rows).most_common(30):
    print(f"   {u!r:24} {n}")
print("\n按错误码分组：")
for e, n in Counter(r[2] for r in rows).most_common():
    print(f"   {e:55} {n}")
