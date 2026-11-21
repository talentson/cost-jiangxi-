# -*- coding: utf-8 -*-
"""汇总 NAS 计价书清单：扩展名、目录（项目）、专业关键词分布。只读。"""
import csv, os, re, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\_tmp\nas_books.csv"
rows = list(csv.DictReader(open(P, encoding="utf-8-sig")))
print("总数", len(rows))
print("扩展名", Counter(r["ext"] for r in rows).most_common())
print("大小合计 %.1f MB" % (sum(int(r["size"]) for r in rows) / 1e6))

# 顶层目录
top = Counter()
proj = Counter()
for r in rows:
    parts = r["path"].split("\\")
    top["\\".join(parts[4:5])] += 1 if len(parts) > 4 else 0
    proj[os.path.dirname(r["path"])] += 1
print("\n顶层（工作空间下）", top.most_common(12))
print("\n目录数", len(proj))
print("文件最多的 15 个目录：")
for d, n in proj.most_common(15):
    print("  %3d  %s" % (n, d))

# 专业关键词
kw = ["建筑", "装饰", "安装", "市政", "园林", "土建", "仿古", "人防", "地铁", "轨道", "修缮", "绿化"]
hit = Counter()
for r in rows:
    name = os.path.basename(r["path"])
    for k in kw:
        if k in name:
            hit[k] += 1
print("\n文件名专业关键词", hit.most_common())
print("\n样例：")
for r in rows[:8]:
    print("  %8.2fMB %s" % (int(r["size"]) / 1e6, r["path"]))
