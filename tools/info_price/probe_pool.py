# -*- coding: utf-8 -*-
"""定位池级 176/10 的确切过滤条件（复算而非硬编码）。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
q = lambda s: c.execute(s).fetchone()
tests = {
    "city only": "issue='2021-06' and city='景德镇'",
    "CITY%": "issue='2021-06' and city='景德镇' and price_scope like 'CITY%'",
    "CITY_市本级": "issue='2021-06' and city='景德镇' and price_scope='CITY_市本级'",
    "CITY% + usable=1": "issue='2021-06' and city='景德镇' and price_scope like 'CITY%'",
    "city + level1": "issue='2021-06' and city='景德镇' and level=1",
}
for k, w in tests.items():
    n, u = q("select count(*), sum(case when usable=0 then 1 else 0 end) from info_price where " + w)
    print("  %-18s 行 %3d  不可用 %2d  可用 %3d" % (k, n, u or 0, n - (u or 0)))
print("\n  分口径:", dict(c.execute("""select price_scope,count(*) from info_price
      where issue='2021-06' and city='景德镇' group by 1""")))
print("  city 取值:", dict(c.execute("""select city,count(*) from info_price
      where issue='2021-06' and city like '景德镇%' group by 1""")))
c.close()
