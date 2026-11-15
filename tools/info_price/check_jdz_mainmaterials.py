# -*- coding: utf-8 -*-
"""看 2021-06 景德镇市本级 176 行里，白改黑主材（钢筋/水泥/碎石/砂/沥青/生石灰）到底有没有。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
IP = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(IP)
cur = con.cursor()
keys = ["螺纹钢", "钢筋", "水泥", "碎石", "砂", "沥青", "石灰", "粉煤灰", "柴油", "水", "电", "石屑", "砖"]
for k in keys:
    rows = list(cur.execute("""select seq,name,spec,unit,price,tax,page from info_price
        where issue='2021-06' and city='景德镇' and price_scope like 'CITY%' and name like ?
        order by name""", (f"%{k}%",)))
    print(f"\n== {k}: {len(rows)} 行 ==")
    for r in rows[:12]:
        print("   ", r)
con.close()
