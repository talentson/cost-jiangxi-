# -*- coding: utf-8 -*-
"""核对 price_scope='CITY_市本级' 是否等价于「景德镇市本级」——按 city 分组看。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
cur = con.cursor()

print("== 2021-06 price_scope=CITY_市本级 的 city 分布 ==")
for r in cur.execute("""select city, count(*) from info_price
    where issue='2021-06' and price_scope='CITY_市本级' group by 1 order by 2 desc"""):
    print("   ", r)

print("\n== 2021-06 全部 city 分布（前 20） ==")
for r in cur.execute("""select city, count(*) from info_price where issue='2021-06'
    group by 1 order by 2 desc limit 20"""):
    print("   ", r)

print("\n== 2021-06 景德镇 相关行（city like 景德镇 or city_parent like 景德镇）==")
for r in cur.execute("""select city, city_parent, price_scope, count(*) from info_price
    where issue='2021-06' and (city like '%景德%' or city_parent like '%景德%')
    group by 1,2,3 order by 4 desc"""):
    print("   ", r)

print("\n== 表结构 ==")
for r in cur.execute("pragma table_info(info_price)"):
    print("   ", r[1], r[2])
con.close()
