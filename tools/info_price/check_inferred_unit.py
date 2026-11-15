# -*- coding: utf-8 -*-
"""核 H3_INFERRED_UNIT 行：unit_norm 是否合法、usable 是否该置 0。"""
import sqlite3
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()

print("=== 全库 hard_error 分布 ===")
for r in cur.execute("select coalesce(hard_error,'(空)'), count(*) from info_price group by 1 order by 2 desc limit 12"):
    print("   ", r)

print("\n=== H3_INFERRED_UNIT 行：unit_norm 取值 ===")
q = """select coalesce(unit_norm,'(NULL)'), count(*) from info_price
       where hard_error like '%H3_INFERRED_UNIT%' group by 1 order by 2 desc limit 15"""
for r in cur.execute(q):
    print("   ", r)

print("\n=== 未处置硬错误（排除 INFERRED）===")
q2 = """select period, count(*) n,
  sum(case when (hard_error like '%H1_%' or hard_error like '%H2_%'
                 or hard_error like '%H3_UNIT_MISSING%' or hard_error like '%H3_UNIT_UNRECOGNIZABLE%')
            and usable=1 then 1 else 0 end) open_
  from info_price group by period order by period"""
bad = []
for p, n, o in cur.execute(q2):
    if o:
        bad.append((p, n, o, round(o / n * 100, 3)))
print("有未处置的期次:", bad if bad else "无")
con.close()
