# -*- coding: utf-8 -*-
"""核引擎 12 条命中里可疑的 4 条：水泥 P.O42.5 / 石屑 / 标准砖 / 中粒式沥青砼 AC-20。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
print("=== 景德镇 2021-06 市本级 全部名称（按名排序，去重） ===")
names = [r[0] for r in cur.execute("""select distinct name from info_price
   where issue='2021-06' and city='景德镇' and price_scope like 'CITY%' order by name""")]
print(len(names), "种")
print("、".join(names))
for kw in ("水泥", "石屑", "砖", "沥青"):
    rows = list(cur.execute("""select seq,name,spec,unit,price,tax,page from info_price
        where issue='2021-06' and city='景德镇' and price_scope like 'CITY%' and name like ?""",
                            (f"%{kw}%",)))
    print(f"\n--- 含「{kw}」: {len(rows)} 行 ---")
    for r in rows[:15]:
        print("   ", r)
con.close()
