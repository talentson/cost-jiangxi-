# -*- coding: utf-8 -*-
"""核引擎报告：2021-06 景德镇市本级 usable=0 的 13 行到底是「序号空」还是「真错位」。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
cols = [c[1] for c in cur.execute("pragma table_info(info_price)")]
print("列:", cols)
sel = ["seq", "name", "spec", "unit", "price", "page", "usable", "unit_status", "price_scope"]
extra = [c for c in ("suspect_flag", "suspect_reason", "conflict_flag", "price_status") if c in cols]
sel = sel + extra
q = f"""select {','.join(sel)} from info_price
        where issue='2021-06' and city='景德镇' and price_scope like 'CITY%'
        order by usable, page, name"""
print("\n=== 2021-06 景德镇市本级 全部行（usable=0 在前） ===")
for r in cur.execute(q):
    print(r)
print("\n计数:", cur.execute("""select usable, count(*) from info_price
    where issue='2021-06' and city='景德镇' and price_scope like 'CITY%' group by usable""").fetchall())
con.close()
