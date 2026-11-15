# -*- coding: utf-8 -*-
"""按 period 统计硬错误与未处置率（处置后残留）。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
rows = list(cur.execute("""
select period,
       count(*) as n,
       sum(case when coalesce(hard_error,'')<>'' then 1 else 0 end) as he,
       sum(case when coalesce(hard_error,'')<>'' and usable=1 then 1 else 0 end) as he_open
from info_price group by period order by period"""))
print(f"{'period':8} {'行数':>7} {'硬错误':>7} {'已标占比':>8} {'未处置':>6} {'未处置率':>8}")
tot = 0
for p, n, he, open_ in rows:
    tot += open_
    print(f"{p:8} {n:7d} {he:7d} {he/n*100:7.3f}% {open_:6d} {open_/n*100:7.3f}%")
print("全库未处置合计", tot)
con.close()
