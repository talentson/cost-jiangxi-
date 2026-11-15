# -*- coding: utf-8 -*-
"""把我的第④类（短名假匹配）与数据侧清单逐行对齐，定位 2,062 / 2,099 的差到底在哪一侧。"""
import csv
import io
import os
import sys
from collections import Counter

sys.path.insert(0, r"D:\dsh\计价软件\tools\qa")
from qa_shortname_classes import cls  # 复用同一份互斥判据

WS = r"D:\dsh\计价软件"
POOL = os.path.join(WS, "out", "信息价", "pool_level_map_v3.csv")
THEIRS = os.path.join(WS, "out", "信息价", "_gate", "短名假匹配_清单.csv")

mine = []
for r in csv.DictReader(io.open(POOL, encoding="utf-8-sig", newline="")):
    if (r.get("level") or "").strip() != "1":
        continue
    if len((r.get("info_name") or "").strip()) <= 2 and cls(r) == "短名假匹配":
        mine.append((r.get("member_code"), r.get("name"), r.get("info_name")))

theirs = []
for r in csv.DictReader(io.open(THEIRS, encoding="utf-8-sig", newline="")):
    if (r.get("判定") or "").strip() == "短名假匹配":
        theirs.append((r.get("member_code"), r.get("name"), r.get("info_name")))

print("我第④类 %d 行；数据侧清单「短名假匹配」%d 行" % (len(mine), len(theirs)))
km = Counter(mine)
kt = Counter(theirs)
only_mine = km - kt
only_theirs = kt - km
print("仅我有 %d 行；仅他有 %d 行" % (sum(only_mine.values()), sum(only_theirs.values())))
for k, v in list(only_mine.items())[:8]:
    print("   仅我有：%s  name=%s info=%s ×%d" % (k[0], k[1], k[2], v))
for k, v in list(only_theirs.items())[:8]:
    print("   仅他有：%s  name=%s info=%s ×%d" % (k[0], k[1], k[2], v))
print("\n交集 %d 行 → %s" % (sum((km & kt).values()),
                            "两侧完全一致" if not only_mine and not only_theirs else "**有差异，见上**"))
