# -*- coding: utf-8 -*-
"""离群可疑价（suspect_reason 含 MAD/P99）在可用池中的规模，以及按期分布。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\信息价\info_price.sqlite?mode=ro", uri=True)
c = con.cursor()
c.execute("select count(*) from info_price where usable=1 and suspect_reason like '%MAD%'")
tot = c.fetchone()[0]
print("可用池中带离群标记(含MAD)行数 =", tot)
c.execute("select count(*) from info_price where usable=1")
print("可用合计 =", c.fetchone()[0], f"占比 {tot/260602*100:.2f}%")
c.execute("""select period, count(*) n from info_price where usable=1 and suspect_reason like '%MAD%'
group by period order by n desc limit 12""")
print("\n按期前 12：")
for r in c.fetchall():
    print("  ", r)
print("\n=== 极端离群（价格量级明显不合材料类别）：T/t 单价 <100 的可用行 ===")
c.execute("""select id,period,page,name,spec,unit,city,price,suspect_reason
from info_price where usable=1 and unit in ('T','t') and price>0 and price<100 order by price""")
for r in c.fetchall():
    print("  ", r)
con.close()
