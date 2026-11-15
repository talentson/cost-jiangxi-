# -*- coding: utf-8 -*-
"""列出 2021-06 景德镇市本级 176 行，并与合盛路项目材料名做交集。"""
import sqlite3
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
IP = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
PJ = r"D:\dsh\计价软件\out\projects\real\白改黑-合盛路\project.db"

con = sqlite3.connect(IP)
cur = con.cursor()
rows = list(cur.execute("""select seq,name,spec,unit,price,tax,page from info_price
   where issue='2021-06' and price_scope='CITY_市本级' and city='景德镇' order by name"""))
print("景德镇市本级行数", len(rows))
cnt = Counter(r[1] for r in rows)
print("材料种类", len(cnt))
for n, c in cnt.most_common(50):
    print(f"   {n} x{c}")
print("\n单位分布", Counter(r[3] for r in rows).most_common())
con.close()

# 合盛路材料名
try:
    pj = sqlite3.connect(PJ)
    pc = pj.cursor()
    tabs = [r[0] for r in pc.execute("select name from sqlite_master where type='table'")]
    print("\nproject.db 表:", tabs)
    for t in ("boq_item", "boq_subitem", "material"):
        if t in tabs:
            cols = [c[1] for c in pc.execute(f"pragma table_info({t})")]
            print(f"  {t} 列:", cols)
    pj.close()
except Exception as exc:  # noqa: BLE001
    print("project.db 读取失败:", exc)
