# -*- coding: utf-8 -*-
"""定位表-05 那 4 条全省命中的实际来源行（含税率换算后反推）。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\信息价\info_price.sqlite?mode=ro", uri=True)
c = con.cursor()

print("=== 标准砖 240×115x53 ===")
c.execute("""select id,page,seq,name,spec,unit,city,price,tax from info_price
where period='2021-06' and (spec like '%240%115%53%' or name like '%标准砖%' or name like '%红机砖%')""")
for r in c.fetchall():
    print("  ", r)

print("\n=== 铁钉 / 圆钉（p122 附近）===")
c.execute("""select id,page,seq,name,spec,unit,city,price,tax from info_price
where period='2021-06' and (name like '%钉%') """)
for r in c.fetchall():
    print("  ", r)

print("\n=== 石屑 ===")
c.execute("""select id,page,seq,name,unit,city,price,tax from info_price
where period='2021-06' and name like '%石屑%'""")
for r in c.fetchall():
    print("  ", r)

print("\n=== p122 全部行（萍乡市新增地材表）前 10 ===")
c.execute("""select id,seq,name,spec,unit,city,price,tax from info_price
where period='2021-06' and page=122 order by id limit 10""")
for r in c.fetchall():
    print("  ", r)
con.close()
