# -*- coding: utf-8 -*-
"""核 p123（萍乡分县市表）库内行结构：是否按 4 个县市各出 1 行，还是每材料只留 1 行。"""
import sqlite3, sys, collections
sys.stdout.reconfigure(encoding="utf-8")
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\信息价\info_price.sqlite?mode=ro", uri=True)
c = con.cursor()
c.execute("""select id,seq,name,spec,unit,city,city_parent,price,price_scope,usable
from info_price where period='2021-06' and page=123 order by id""")
rows = c.fetchall()
print("库内 p123 行数:", len(rows))
print("城市分布:", collections.Counter(r[5] for r in rows))
print()
for r in rows[:30]:
    print("  ", r)
con.close()
