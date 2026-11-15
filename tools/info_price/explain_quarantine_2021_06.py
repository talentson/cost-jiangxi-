# -*- coding: utf-8 -*-
"""2021-06 不可用行按原因拆解（回答引擎 252 vs 661 的差异）。"""
import sqlite3
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()

print("=== 2021-06 总行数 / usable 分布 ===")
print(cur.execute("select usable, count(*) from info_price where issue='2021-06' group by 1").fetchall())

print("\n=== 2021-06 usable=0 按 suspect_reason ===")
for r in cur.execute("""select coalesce(nullif(suspect_reason,''),'(空)'), count(*)
   from info_price where issue='2021-06' and usable=0 group by 1 order by 2 desc"""):
    print("   ", r)

print("\n=== 2021-06 usable=0 按 hard_error ===")
for r in cur.execute("""select coalesce(nullif(hard_error,''),'(空)'), count(*)
   from info_price where issue='2021-06' and usable=0 group by 1 order by 2 desc"""):
    print("   ", r)

print("\n=== 2021-06 usable=0 同时 hard_error 为空 且 suspect_reason 空 ===")
print(cur.execute("""select count(*) from info_price where issue='2021-06' and usable=0
   and length(coalesce(hard_error,''))=0 and length(coalesce(suspect_reason,''))=0""").fetchone())
con.close()
