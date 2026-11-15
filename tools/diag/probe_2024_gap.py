# -*- coding: utf-8 -*-
"""2024-06 覆盖率为何低于 2021-06：看口径池构成与未覆盖五档。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, os.path.join(WS, "tools", "reports"))

import info_price as IP            # noqa: E402
import gen_material_diff as GMD     # noqa: E402

ip = IP.InfoPrice()
con = ip._con()
print("-- 2024-06 按 price_scope 行数（全库）--")
for r in con.execute("select price_scope, count(*) from info_price where period='2024-06' "
                     "group by 1 order by 2 desc"):
    print("   ", r)
print("-- 2024-06 景德镇 市本级 可用行里 name 命中样例 --")
for r in con.execute("select name,spec,unit,price,usable from info_price where period='2024-06' "
                     "and city='景德镇' and price_scope like 'CITY%' limit 8"):
    print("   ", r)
con.close()

plan = GMD.build(db=os.path.join(WS, "out", "projects", "real", "白改黑-合盛路",
                                 "project.db"),
                 ver="v2", period="2024-06", ip=ip, city="景德镇",
                 scopes=("CITY", "PROVINCE"))
plan.update(GMD.match_stats(plan))
print("\n匹配统计 2024-06：", {k: plan[k] for k in ("需计价行", "已匹配行", "未匹配行", "本表匹配率")})
print("五档 2024-06：")
for b in GMD.bucket_stats(plan):
    print("   %-24s 条数 %-3s 占比 %s" % (b["档"], b["条数"], b["占比"]))
print("\n2021-06 对照五档：")
plan1 = GMD.build(db=os.path.join(WS, "out", "projects", "real", "白改黑-合盛路",
                                  "project.db"),
                  ver="v2", period="2021-06", ip=ip, city="景德镇",
                  scopes=("CITY", "PROVINCE"))
plan1.update(GMD.match_stats(plan1))
for b in GMD.bucket_stats(plan1):
    print("   %-24s 条数 %-3s 占比 %s" % (b["档"], b["条数"], b["占比"]))
