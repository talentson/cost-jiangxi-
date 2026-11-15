# -*- coding: utf-8 -*-
"""库现状快查：2026-06 行数、REF 占位、冲突标记、usable 三档。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect("file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro", uri=True)
cur = c.cursor()
q = lambda s: cur.execute(s).fetchone()[0]
print("2026-06 行数 =", q("select count(*) from info_price where period='2026-06'"))
print("REF_OTHER_TABLE 占位 =", q("select count(*) from info_price where price_status='REF_OTHER_TABLE'"))
print("price_suspect=1 =", q("select count(*) from info_price where ifnull(price_suspect,0)=1"))
print("suspect_flag=PENDING_50X =", q("select count(*) from info_price where suspect_flag='PENDING_50X'"))
print("usable=0 =", q("select count(*) from info_price where usable=0"))
print("usable=1 =", q("select count(*) from info_price where ifnull(usable,1)=1"))
print("全库 =", q("select count(*) from info_price"), "行 /", q("select count(distinct period) from info_price"), "期")
