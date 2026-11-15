# -*- coding: utf-8 -*-
"""核 2021-06 池（景德镇市本级 176 行）来自哪些页，是否落在 L3 分县市表页上。"""
import sqlite3, sys, collections
sys.stdout.reconfigure(encoding="utf-8")
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\信息价\info_price.sqlite?mode=ro", uri=True)
c = con.cursor()

c.execute("""select page, count(*) from info_price
where period='2021-06' and city like '%景德镇%' group by page order by 2 desc""")
print("池（city 含景德镇）按页:")
for r in c.fetchall():
    print("  ", r)

c.execute("""select count(*) from info_price where period='2021-06' and city like '%景德镇%'""")
print("池合计:", c.fetchone()[0])

c.execute("""select city, count(*) from info_price where period='2021-06' group by city order by 2 desc limit 20""")
print("\n2021-06 全期 city 分布 top20:")
for r in c.fetchall():
    print("  ", r)

c.execute("""select count(*) from info_price where period='2021-06' and city='全省'""")
print("\n2021-06 city='全省' 行数:", c.fetchone()[0])

# 全省行里是否含景德镇所属县市名（乐平/浮梁/珠山/昌江）
c.execute("""select id,name,spec,city,price,page from info_price
where period='2021-06' and city='全省' and (name like '%乐平%' or name like '%浮梁%') limit 5""")
print("全省行中含乐平/浮梁的样例:", c.fetchall())
con.close()
