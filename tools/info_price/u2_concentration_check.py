# -*- coding: utf-8 -*-
"""第二轮：单位不可换算是否长尾、品目不同里有多少是设备/仪表（本就不该在建材信息价里找价）。"""
import csv
import os
import re
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
SRC = os.path.join(WS, "out", "信息价", "pool_level_map_v3.csv")
rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))

unit_miss = [r for r in rows if r["category"] == "单位不可换算"]
item_diff = [r for r in rows if r["category"] == "品目不同"]

print("== A) 单位不可换算 10,213 行的集中度（族维度） ==")
c = Counter(r["family"] for r in unit_miss)
tot = sum(c.values())
acc = 0
for i, (fam, n) in enumerate(c.most_common(15), 1):
    acc += n
    print("  %2d. %-18s %5d  累计占比 %5.1f%%" % (i, fam, n, 100.0 * acc / tot))
print("  族数 = %d（均值 %.1f 行/族）" % (len(c), tot / len(c)))

print("\n== B) 单位不可换算：池单位是否为空 / 是否同量纲别名 ==")
empty = sum(1 for r in unit_miss if not (r["unit"] or "").strip())
print("  池单位为空      : %5d" % empty)
UA = {"个", "只", "套", "副", "片", "块", "根", "条", "张", "件", "支", "组", "对", "台", "座"}
alias = [r for r in unit_miss if (r["unit"] or "").strip() in UA]
print("  同量纲别名单位  : %5d（个/只/套/副/片/块/根/条/张/件/支/组/对/台/座）" % len(alias))
mass = {"t", "kg", "g"}
vol = {"m3", "L", "ml"}
area = {"m2"}
length = {"m", "km", "mm"}
for nm, s in (("质量类", mass), ("体积类", vol), ("面积类", area), ("长度类", length)):
    k = sum(1 for r in unit_miss if (r["unit"] or "").strip() in s)
    print("  %-8s 单位: %5d" % (nm, k))
other = [r for r in unit_miss if (r["unit"] or "").strip() not in UA | mass | vol | area | length]
print("  其余单位        : %5d  样例: %s" % (
    len(other), ", ".join(sorted({(r["unit"] or "<空>") for r in other})[:20])))

print("\n== C) 品目不同 10,393：设备/仪表/机械 粗分（按名称关键词，需人工复核） ==")
KW_EQUIP = ("仪", "机", "车", "泵", "试验", "测量", "测定", "表箱", "设备", "钻", "铣", "刨",
            "焊机", "压缩机", "起重机", "运输", "台班", "电子", "传感", "采集", "分析")
KW_MACH = ("载重汽车", "平板拖车", "自卸汽车", "空气压缩机", "电焊机", "剪板机", "顶管设备",
           "全站仪", "水准仪", "经纬仪", "塔吊", "卷扬机", "搅拌机", "振捣器")
eq = [r for r in item_diff if any(k in r["name"] for k in KW_EQUIP)]
mach = [r for r in item_diff if any(k in r["name"] for k in KW_MACH)]
print("  含设备/仪表关键词: %5d  (%.1f%%)" % (len(eq), 100.0 * len(eq) / len(item_diff)))
print("  含施工机械关键词  : %5d" % len(mach))
print("  其余（可能是真材料）: %5d  (%.1f%%)" % (
    len(item_diff) - len(eq), 100.0 * (len(item_diff) - len(eq)) / len(item_diff)))

print("\n  其余类（可能真材料）按族前 15：")
rest = [r for r in item_diff if not any(k in r["name"] for k in KW_EQUIP)]
for fam, n in Counter(r["family"] for r in rest).most_common(15):
    ex = next(r["name"] for r in rest if r["family"] == fam)
    print("    %-16s %4d  例: %s" % (fam, n, ex[:34]))

print("\n== D) 全库单位为空的行（可能是归一失败而非真缺） ==")
for cat, n in Counter(r["category"] or "<空>" for r in rows if not (r["unit"] or "").strip()).most_common():
    print("  %-18s %5d" % (cat, n))
