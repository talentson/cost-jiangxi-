# -*- coding: utf-8 -*-
"""核 表-05 那 4 条「全省参考」是否来自 L3 分县市页（若是，则该价实为某县价，属误标）。"""
import sqlite3, sys, collections
sys.stdout.reconfigure(encoding="utf-8")
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\信息价\info_price.sqlite?mode=ro", uri=True)
c = con.cursor()

for kw in ("电焊条", "铁钉", "圆钉"):
    c.execute("""select id,page,seq,name,spec,unit,city,price,price_scope,usable
                 from info_price where period='2021-06' and name like ?""", (f"%{kw}%",))
    rows = c.fetchall()
    print(f"--- {kw}: {len(rows)} 行")
    for r in rows[:6]:
        print("   ", r)

print("\n=== 2021-06 p76 / p122 的 city 构成 ===")
for p in (76, 122):
    c.execute("select city, count(*) from info_price where period='2021-06' and page=? group by 1", (p,))
    print(f"  p{p}:", c.fetchall())

print("\n=== 2021-06 每页「全省行/总行」比例最高的 12 页（候选 L3 页） ===")
c.execute("""select page,
       sum(case when city='全省' then 1 else 0 end) prov,
       count(*) tot
from info_price where period='2021-06' group by page
having prov>0 order by (prov*1.0/tot) desc, prov desc limit 12""")
for r in c.fetchall():
    print("  ", r)
con.close()
