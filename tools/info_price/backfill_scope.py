# -*- coding: utf-8 -*-
"""给 2023–2026 的历史行补 price_scope / city_parent（这些行城市已解析，但四档 scope 未标）。
并做 period 自检（Chief 要求入库末尾必跑）。
用法：python backfill_scope.py
"""
import os, re, sqlite3, sys
sys.path.insert(0, os.path.join(r"D:\dsh\计价软件", "tools", "info_price"))
sys.stdout.reconfigure(encoding="utf-8")
from city_scope import norm_city

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
cur = con.cursor()
rows = cur.execute("select id, city, ifnull(city_parent,'') from info_price where price_scope is null").fetchall()
print("待补 scope 行 %d" % len(rows))
upd = []
for rid, city, parent in rows:
    s, p = norm_city(city, parent)
    upd.append((s, p, rid))
cur.executemany("update info_price set price_scope=?, city_parent=? where id=?", upd)
con.commit()
print("已补 %d 行" % len(upd))
print("\n== 全库 scope 分布 ==")
for s, n in cur.execute("select price_scope, count(*) from info_price group by 1 order by 2 desc"):
    print("  %-14s %7d" % (s, n))
# period 自检
bad = cur.execute("""select count(*) from info_price
                     where period is null or period not glob '[0-9][0-9][0-9][0-9]-[0-9][0-9]'""").fetchone()[0]
print("\nperiod 非法行数 = %d（必须 0）" % bad)
dup = cur.execute("""select period, count(distinct issue) c from info_price group by period having c>1""").fetchall()
print("一 period 多 issue：", dup or "无")
n = cur.execute("select count(distinct period) from info_price").fetchone()[0]
print("period 数 =", n)
con.close()
