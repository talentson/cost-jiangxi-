# -*- coding: utf-8 -*-
"""单位跨量纲 / 品目不同 的候选面统计（只读，不改库、不改规则表）。

输入：out\\信息价\\pool_level_map_v3.csv（信息价匹配逐行结果）
输出：控制台统计 + out\\信息价\\_gate\\单位与品目_候选面.csv
"""
import csv
import os
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
GATE = os.path.join(WS, "out", "信息价", "_gate")
SRC = os.path.join(WS, "out", "信息价", "pool_level_map_v3.csv")

rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
print("总行数 =", len(rows))
print("列 =", list(rows[0].keys()))

cat = Counter(r["category"] or "<空>" for r in rows)
print("\n== category 分布 ==")
for k, v in cat.most_common():
    print("  %-22s %6d" % (k, v))

lev = Counter(r["level"] for r in rows)
print("\n== level 分布 ==", dict(sorted(lev.items())))

unit_miss = [r for r in rows if r["category"] == "单位不可换算"]
item_diff = [r for r in rows if r["category"] == "品目不同"]
no_item = [r for r in rows if r["category"] == "信息价确无此项"]
spec_bad = [r for r in rows if r["category"] == "规格档不符"]

print("\n== 单位不可换算：按 (族, 池单位) 前 25 ==")
c1 = Counter((r["family"], r["unit"] or "<空>") for r in unit_miss)
for (fam, u), n in c1.most_common(25):
    print("  %-16s %-8s %6d" % (fam, u, n))

print("\n== 单位不可换算：按族合计前 20 ==")
c2 = Counter(r["family"] for r in unit_miss)
for fam, n in c2.most_common(20):
    us = Counter(r["unit"] or "<空>" for r in unit_miss if r["family"] == fam)
    print("  %-16s %6d   单位: %s" % (fam, n, ", ".join("%s×%d" % (u, k) for u, k in us.most_common(4))))

print("\n== 品目不同：按族合计前 20 ==")
c3 = Counter(r["family"] for r in item_diff)
for fam, n in c3.most_common(20):
    print("  %-16s %6d" % (fam, n))

print("\n== 品目不同：取 12 个代表名（看是「名称写法差」还是「真不同品目」） ==")
seen = defaultdict(int)
for r in item_diff:
    if seen[r["family"]] < 2:
        seen[r["family"]] += 1
        if sum(seen.values()) <= 24:
            print("  [%s] %s | 规格=%s | 单位=%s" % (r["family"], r["name"], r["spec"], r["unit"]))

print("\n== 信息价确无此项：按族前 15 ==")
for fam, n in Counter(r["family"] for r in no_item).most_common(15):
    print("  %-16s %6d" % (fam, n))

print("\n== 规格档不符：按族前 10 ==")
for fam, n in Counter(r["family"] for r in spec_bad).most_common(10):
    print("  %-16s %6d" % (fam, n))

out = os.path.join(GATE, "单位与品目_候选面.csv")
with open(out, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["类别", "族", "池单位", "行数", "候选单位（该族池内出现的全部单位）"])
    fam_units = defaultdict(Counter)
    for r in unit_miss:
        fam_units[r["family"]][r["unit"] or "<空>"] += 1
    for (fam, u), n in c1.most_common():
        w.writerow(["单位不可换算", fam, u, n,
                    "; ".join("%s:%d" % (x, y) for x, y in fam_units[fam].most_common())])
    for fam, n in c3.most_common():
        w.writerow(["品目不同", fam, "", n, ""])
    for fam, n in Counter(r["family"] for r in no_item).most_common():
        w.writerow(["信息价确无此项", fam, "", n, ""])
print("\n-> %s" % out)
