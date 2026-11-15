# -*- coding: utf-8 -*-
"""未覆盖清单摘要（按五档分组，带下一步动作），供定稿与报告引用。"""
import collections
import csv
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
plan = GMD.build(db=os.path.join(PROJ, "project.db"), ver="v2", period="2021-06",
                 ip=ip, city="景德镇", scopes=("CITY", "PROVINCE"))
plan.update(GMD.match_stats(plan))
fp = GMD.write_unmatched_csv(plan, os.path.join(PROJ, "out"), "合盛路")
rows = list(csv.DictReader(open(fp, encoding="utf-8-sig")))
by = collections.defaultdict(list)
for r in rows:
    by[r["归因档"]].append((r["名称"], r["规格"], r["单位"], r["项目用量"], r["下一步动作"]))
out = {}
print("未覆盖附表 %d 条（%s）" % (len(rows), os.path.basename(fp)))
for k, v in sorted(by.items(), key=lambda x: -len(x[1])):
    out[k] = {"条数": len(v), "下一步动作": v[0][4], "材料": [
        "%s%s(%s)" % (n, (" " + s) if s else "", u or "-") for n, s, u, _q, _a in v]}
    print("\n[%s] %d 条 → %s" % (k, len(v), v[0][4]))
    print("   " + "、".join("%s%s(%s)" % (n, (" " + s) if s else "", u or "-")
                           for n, s, u, _q, _a in v))
p = os.path.join(WS, "out", "信息价", "_gate", "表05_合盛路_未覆盖五档.json")
json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("\n→", p)
