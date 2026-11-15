# -*- coding: utf-8 -*-
"""看 GBQ6 Config.ini 全文：那条「江西13清单规范XML3.3标准」挂在哪个节、什么 key。"""
import os, zipfile

BASE = r"D:\dsh\计价软件\samples\GBQ样本"
for f in ["景德镇市第五人民医院传染病大楼（综合楼）-审核（土建）清单内1.GBQ6",
          "景德镇市第五人民医院传染病大楼（综合楼）-审核（土建）清单外1.GBQ6"]:
    p = os.path.join(BASE, f)
    with zipfile.ZipFile(p) as z:
        t = z.read("GSPFiles/Config.ini").decode("gbk", errors="replace")
    print("=" * 78)
    print(f, len(t), "B")
    print("-" * 78)
    for i, line in enumerate(t.splitlines()):
        print("%3d | %s" % (i, line))
