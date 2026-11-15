# -*- coding: utf-8 -*-
"""查 2021-10 p110 中钢板/同页钢板族各行，看 price=9.0 的来源与可用状态。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\信息价\info_price.sqlite?mode=ro", uri=True)
c = con.cursor()
print("=== 2021-10 p110 钢板/铁件/钢管 各行 ===")
c.execute("""select id,seq,name,spec,unit,city,price,tax,usable,hard_error,suspect_reason,price_scope,price_src,match_suspect
from info_price where period='2021-10' and page=110 order by id""")
for r in c.fetchall():
    print(" ", r)

print("\n=== 2021-10 全期 price<=10 且 unit in ('T','t') 的行数 ===")
c.execute("""select count(*) from info_price where period='2021-10' and unit in ('T','t') and price>0 and price<=10""")
print("  ", c.fetchone()[0])

print("\n=== 全库：unit in (T,t) 且 0<price<=10 的可用行 ===")
c.execute("""select period, count(*) from info_price where unit in ('T','t') and price>0 and price<=10 and usable=1
group by period order by 2 desc limit 15""")
for r in c.fetchall():
    print("  ", r)
con.close()
