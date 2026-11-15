# -*- coding: utf-8 -*-
"""只读统计当前 info_price.sqlite 的真实规模（用于仲裁引擎与数据侧的数字差异）。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
print("issues", cur.execute("select count(distinct issue) from info_price").fetchone()[0])
print("rows", cur.execute("select count(*) from info_price").fetchone()[0])
print("2021 rows", cur.execute("select count(*) from info_price where issue like '2021-%'").fetchone()[0])
print("2021-06", cur.execute("select count(*) from info_price where issue='2021-06'").fetchone()[0])
print("\n按年 (年, 期数, 行数):")
for r in cur.execute("select substr(issue,1,4) y, count(distinct issue), count(*) from info_price group by y order by y"):
    print("   ", r)
print("\n2021 在库期次:", [r[0] for r in cur.execute(
    "select distinct issue from info_price where issue like '2021-%' order by 1")])
print("\n2023 在库期次:", [r[0] for r in cur.execute(
    "select distinct substr(issue,1,10) from info_price where issue like '2023%' order by 1")])
print("\n景德镇 2021-06:", cur.execute(
    "select count(*) from info_price where issue='2021-06' and city='景德镇' and price_scope like 'CITY%'").fetchone()[0])
con.close()
