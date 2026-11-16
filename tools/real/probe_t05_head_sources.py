# -*- coding: utf-8 -*-
"""探表-05 抬头填数所需的原始形状（只读）：五数 JSON / 表-05 出件 JSON / 期次登记。"""
import json
import os
import sys

WS = r"D:\dsh\计价软件"
CAND = [
    os.path.join(WS, "out", "信息价", "_gate", "表05_合盛路_五个数.json"),
    os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "out",
                 "表-05_主要材料及价差_合盛路.json"),
    os.path.join(WS, "out", "信息价", "期次登记.json"),
    os.path.join(WS, "out", "信息价", "城市列位校验.json"),
]


def keys(d, depth=0, maxd=2):
    if not isinstance(d, dict) or depth > maxd:
        return
    for k, v in d.items():
        if isinstance(v, dict):
            print("  " * (depth + 1) + "%s: dict(%d)" % (k, len(v)))
            if depth < maxd:
                keys(v, depth + 1, maxd)
        elif isinstance(v, list):
            print("  " * (depth + 1) + "%s: list(%d)%s"
                  % (k, len(v), (" 首项键=" + str(sorted(v[0].keys()))[:160]) if v and isinstance(v[0], dict) else ""))
        else:
            print("  " * (depth + 1) + "%s = %r" % (k, v))


for p in CAND:
    print("=" * 78)
    print(p)
    if not os.path.exists(p):
        print("  [不存在]")
        continue
    try:
        d = json.load(open(p, encoding="utf-8"))
    except Exception as e:
        print("  读取失败：%s" % e)
        continue
    keys(d)
print("=" * 78)
print("SHAPE_DONE")
