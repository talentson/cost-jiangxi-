# -*- coding: utf-8 -*-
"""引擎通用性验证：同一套判据跑 2024-06（只验引擎，不代表白改黑换期），不覆盖 2021-06 产物。"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, os.path.join(WS, "tools", "reports"))

import info_price as IP            # noqa: E402
import gen_material_diff as GMD     # noqa: E402

PROJ = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路")
ip = IP.InfoPrice()
out = {}
for period in ("2021-06", "2024-06"):
    plan = GMD.build(db=os.path.join(PROJ, "project.db"), ver="v2", period=period,
                     ip=ip, city="景德镇", scopes=("CITY", "PROVINCE"))
    plan.update(GMD.match_stats(plan))
    rl = GMD.rate_lines(plan)
    st, _n = IP.city_reliability(period)
    q = IP.city_quarantine(period)
    con = ip._con()
    pool = con.execute("select count(*) from info_price where period=? and city='景德镇' "
                       "and price_scope like 'CITY%'", (period,)).fetchone()[0]
    usable = con.execute("select count(*) from info_price where period=? and city='景德镇' "
                         "and price_scope like 'CITY%' and usable=1", (period,)).fetchone()[0]
    con.close()
    out[period] = {
        "状态": st, "期隔离行": q.get("rows"), "期隔离比例%": q.get("pct"),
        "景德镇市本级池": pool, "其中可用": usable,
        "需计价行": plan["需计价行"], "可算行": len(plan["可算"]),
        "市本级命中": rl["市本级命中"], "全省参考": rl["全省参考"],
        "匹配率": rl["合计展示率"], "分口径价差": plan["分口径价差合计"],
    }
    print("%s %s" % (period, json.dumps(out[period], ensure_ascii=False)))
p = os.path.join(WS, "out", "信息价", "_gate", "引擎通用性验证_2024-06.json")
json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("→", p)
