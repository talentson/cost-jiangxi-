# -*- coding: utf-8 -*-
"""机械/仪器项单列一档：产出 v4 统计（新旧并列，不覆盖 v3）。

口径（Chief 2026-11-13）：
  · 判据两类证据——单位 ∈ {台班,台,部,台时,台日}，或名称命中仪表/机械词；
  · 单列「机械/仪器项」一档，从材料价匹配分母剔除；
  · **新旧两个未命中率必须并列**，不许只报变好那个。

输入：out\\信息价\\pool_level_map_v3.csv
输出：out\\信息价\\_gate\\level_stats_v4_含机械分档.json
"""
import csv
import json
import os
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
GATE = os.path.join(WS, "out", "信息价", "_gate")
SRC = os.path.join(WS, "out", "信息价", "pool_level_map_v3.csv")
V3 = os.path.join(WS, "out", "信息价", "level_stats_v3.json")

MACH_UNITS = {"台班", "台", "部", "台时", "台日"}
KW_MACH = ("分析仪", "示波", "记录仪", "测试仪", "测量仪", "全站仪", "水准仪", "经纬仪",
           "电焊机", "焊机", "压缩机", "起重机", "搅拌机", "振捣", "卷扬机", "载重汽车",
           "自卸汽车", "平板拖车", "剪板机", "顶管设备", "钻机", "空压机", "发电机",
           "水泵", "试验机", "探伤", "检测仪", "测温仪", "流量计", "压力表")
NON_MATERIAL_UNITS = {"元", "%", "项", "工日"}


def is_mach(r):
    u = (r.get("unit") or "").strip()
    nm = r.get("name") or ""
    return u in MACH_UNITS or any(k in nm for k in KW_MACH)


rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
v3 = json.load(open(V3, encoding="utf-8"))

non_mat = [r for r in rows if r["category"] == "非材料项"]
mach = [r for r in rows if r["category"] != "非材料项" and is_mach(r)]
print("池行数 %d｜非材料项 %d｜机械/仪器项 %d" % (len(rows), len(non_mat), len(mach)))

# 未命中 = level != 1（v3: 分母 35,361 = 35,743 − 382）
old_den, old_miss = v3["denominator"], v3["denominator"] - v3["level1"]
new_den = old_den - len(mach)
# 机械/仪器里已命中 level=1 的极少，逐行算，别假设
mach_hit = sum(1 for r in mach if r["level"] == "1")
new_miss = old_miss - (len(mach) - mach_hit)

old_rate = 100.0 * old_miss / old_den
new_rate = 100.0 * new_miss / new_den

print("\n== 未命中率（新旧并列，取价能力未变） ==")
print("  旧（v3 口径）   %d / %d = %.2f%%" % (old_miss, old_den, old_rate))
print("  新（剔机械仪器）%d / %d = %.2f%%" % (new_miss, new_den, new_rate))
print("  差额：分母 −%d、分子 −%d（其中 level=1 命中被剔 %d 行）"
      % (len(mach), len(mach) - mach_hit, mach_hit))

# 分类：机械/仪器项单列，其余沿用 v3
cats = dict(v3["categories"])
cats.pop("机械/仪器项", None)
cats["机械/仪器项"] = len(mach)
lvl = Counter(r["level"] or "空" for r in mach)
print("\n  机械/仪器项 level 分布：", dict(sorted(lvl.items())))
print("  台班类 %d / %d（%.1f%%）" % (
    sum(1 for r in mach if r["unit"] == "台班"), len(mach),
    100.0 * sum(1 for r in mach if r["unit"] == "台班") / len(mach)))

out = {
    "版本": "v4",
    "口径": "机械/仪器项单列一档，从材料价匹配面剔除；新旧两个未命中率并列，不覆盖 v3",
    "依据": "单位∈{台班,台,部} 或 名称命中仪表/机械词；清单见 _gate\\机械仪器项_清单.csv",
    "total": len(rows),
    "non_material": len(non_mat),
    "mach_instrument": len(mach),
    "旧口径": {"denominator": old_den, "miss": old_miss, "miss_rate": round(old_rate, 4)},
    "新口径": {"denominator": new_den, "miss": new_miss, "miss_rate": round(new_rate, 4)},
    "levels": {"level1": v3["level1"], "level3": v3["level3"], "level0": v3["level0"],
               "level1_rate": v3["level1_rate"]},
    "categories": cats,
    "警示": "新口径看起来变好（71.79%→69.83%），但取价能力一分未增：只是把不该在材料价里"
            "找价的行移出分母。对外引用必须两个数并列。",
}
p = os.path.join(GATE, "level_stats_v4_含机械分档.json")
json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("\n-> %s" % p)
