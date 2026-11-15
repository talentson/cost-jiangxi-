# -*- coding: utf-8 -*-
"""核 2021-06 景德镇市本级 柴油/水 的行数与价格（判断引擎「待择价/排序」说法）。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
for kw in ("柴油", "水", "汽油"):
    rows = list(cur.execute("""select seq,name,spec,unit,price,tax,page,price_scope,city
        from info_price where issue='2021-06' and city='景德镇' and price_scope like 'CITY%'
          and name like ? and usable=1""", (f"%{kw}%",)))
    print(f"--- 景德镇市本级 含「{kw}」 {len(rows)} 行 ---")
    for r in rows:
        print("   ", r)
print("\n--- 柴油跨口径看（景德镇 + 全省） ---")
for r in cur.execute("""select issue,city,price_scope,seq,name,spec,unit,price,tax,page from info_price
    where issue='2021-06' and name='柴油' and usable=1 order by price_scope, city"""):
    print("   ", r)
con.close()
