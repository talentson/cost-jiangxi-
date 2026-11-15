# -*- coding: utf-8 -*-
"""检查 2021-06 景德镇市本级 176 行覆盖了哪些材料，判断「0 可算」是数据事实还是键错。"""
import sqlite3
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
cur = con.cursor()

print("== issues 数 ==", cur.execute("select count(distinct issue) from info_price").fetchone())
print("== 2021-06 各 scope ==")
for r in cur.execute("select price_scope, count(*) from info_price where issue='2021-06' group by 1 order by 2 desc"):
    print("   ", r)

print("\n== 2021-06 CITY_市本级 名称（前 40，按行数） ==")
rows = list(cur.execute("""
  select name, spec, unit, price, city, city_parent
  from info_price where issue='2021-06' and price_scope='CITY_市本级'
"""))
print("总行数", len(rows))
cnt = Counter(r[0] for r in rows)
for n, c in cnt.most_common(40):
    print(f"   {n} x{c}")

print("\n== 市本级单位分布 ==", cur.execute(
    "select unit, count(*) from info_price where issue='2021-06' and price_scope='CITY_市本级' group by 1 order by 2 desc").fetchall())

print("\n== 全省价 2021-06 名称 top20 ==")
for r in cur.execute("""select name, count(*) from info_price
     where issue='2021-06' and price_scope='PROVINCE_全省' group by 1 order by 2 desc limit 20"""):
    print("   ", r)

con.close()
