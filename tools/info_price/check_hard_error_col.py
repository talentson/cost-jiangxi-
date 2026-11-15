# -*- coding: utf-8 -*-
"""查 hard_error 字段语义：取值分布 + usable=1 且 hard_error 非空的样例。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
print("2021-06 hard_error 取值分布:")
for r in cur.execute("select coalesce(hard_error,'(空)'), count(*) from info_price "
                     "where issue='2021-06' group by 1 order by 2 desc limit 10"):
    print("   ", r)

print("\n2021-06 hard_error 非空且 usable=1 的样例:")
for r in cur.execute("select id,seq,name,unit,price,usable,hard_error,review_flag,suspect_reason "
                     "from info_price where issue='2021-06' and length(coalesce(hard_error,''))>0 "
                     "and usable=1 limit 10"):
    print("   ", r)
con.close()
