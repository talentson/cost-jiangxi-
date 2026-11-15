# -*- coding: utf-8 -*-
"""清理 out\\real 下被新口径取代的旧逐路目录（<路名>\\*.csv，已被 settle\\/audit\\ 取代），并做交付清单核验。"""
import os, shutil, csv

ROOT = r"D:\dsh\计价软件"
OUT = os.path.join(ROOT, "out", "real")
ROADS = ["丰源路", "兴园路", "创元路", "合盛路", "梧桐大道附属", "正佳路", "滨江西路",
         "瓷苑路", "直航路", "致远路", "长城创域路", "长虹路", "龙井路"]
removed = []
for r in ROADS:
    d = os.path.join(OUT, r)
    if os.path.isdir(d):
        shutil.rmtree(d)
        removed.append(r)
print("删除旧逐路目录:", len(removed), removed)

print("")
print("== out\\real 顶层")
for f in sorted(os.listdir(OUT)):
    p = os.path.join(OUT, f)
    print("   %-40s %s" % (f, ("DIR" if os.path.isdir(p) else "%d B" % os.path.getsize(p))))

print("")
print("== 13 路平铺清单明细")
for r in ROADS:
    p = os.path.join(OUT, r + "_清单明细.csv")
    n = sum(1 for _ in open(p, encoding="utf-8-sig")) - 1 if os.path.exists(p) else -1
    print("   %-8s %s 行=%d" % (r, "OK" if n >= 0 else "缺失", n))
