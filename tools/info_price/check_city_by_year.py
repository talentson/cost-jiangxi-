# -*- coding: utf-8 -*-
"""检查 2023–2026 各期库里 city 分布：是否只有「全省」→ 说明分市（竖版单市表）页未入解析。"""
import os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
print("== 2024-06 的 city 分布 ==")
for c, n in con.execute("""select city, count(*) from info_price where period='2024-06'
                           group by city order by 2 desc limit 12"""):
    print("  %-12s %6d" % (c, n))
print("\n== 各年 city 去重数 ==")
for y, n, k in con.execute("""select substr(period,1,4) y, count(distinct city), count(*)
                              from info_price group by y order by y"""):
    print("  %s  城市 %2d 种  行 %7d" % (y, n, k))
print("\n== 分市/市本级行占比（按年）==")
for y, n1, n2 in con.execute("""select substr(period,1,4), sum(case when price_scope like 'CITY%' then 1 else 0 end),
                                       sum(case when price_scope like 'COUNTY%' then 1 else 0 end)
                                from info_price group by 1 order by 1"""):
    print("  %s  CITY_市本级 %6d  COUNTY_县区 %6d" % (y, n1 or 0, n2 or 0))
con.close()
