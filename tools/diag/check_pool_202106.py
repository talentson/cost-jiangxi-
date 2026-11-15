# -*- coding: utf-8 -*-
"""核对景德镇 2021-06 市本级池：总行 / usable 分布 / 进池行（usable=1 且单位可用）。"""
import sqlite3
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
import info_price as IP  # noqa: E402

DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
base = ("select %s from info_price where issue='2021-06' and city='景德镇' "
        "and price_scope like 'CITY%%'")
print("总行            ", c.execute(base % "count(*)").fetchone()[0])
print("usable=1        ", c.execute(base % "count(*)").fetchone()[0],
      c.execute("select count(*) from info_price where issue='2021-06' and city='景德镇' "
                "and price_scope like 'CITY%' and usable=1").fetchone()[0])
print("usable=0 明细：")
for r in c.execute("select name,spec,unit,price,usable,coalesce(suspect_reason,'') "
                   "from info_price where issue='2021-06' and city='景德镇' "
                   "and price_scope like 'CITY%' and usable<>1"):
    print("   ", r)
c.close()

ip = IP.InfoPrice()
pool, _n = ip._period_pool("2021-06", "景德镇", False, True, False)
n_city = len([1 for sc, _r in pool if str(sc).startswith("CITY_")])
print("\n进池（usable=1 + 单位可用）CITY 行 =", n_city)
print("warnings =", ip.warnings)
