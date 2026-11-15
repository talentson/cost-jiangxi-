# -*- coding: utf-8 -*-
import sqlite3

c = sqlite3.connect(r"file:out\信息价\info_price.sqlite?mode=ro", uri=True)
print("-- 2021-06 景德镇 名称=水 --")
for r in c.execute("select name,spec,unit,price,tax,page,seq,city,price_scope,usable,"
                   "unit_status from info_price where issue='2021-06' and name='水' "
                   "and city='景德镇'"):
    print("  ", r)
print("-- 景德镇 CITY 行 usable 分布 --")
for r in c.execute("select usable,count(*) from info_price where issue='2021-06' "
                   "and city='景德镇' and price_scope like 'CITY%' group by 1"):
    print("  ", r)
print("-- usable=0 的景德镇 CITY 行 --")
for r in c.execute("select name,spec,unit,price,page,seq,suspect_flag,suspect_reason "
                   "from info_price where issue='2021-06' and city='景德镇' "
                   "and price_scope like 'CITY%' and usable=0"):
    print("  ", r)
