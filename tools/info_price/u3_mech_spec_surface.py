# -*- coding: utf-8 -*-
"""第三轮：机械/仪器项切分 + 名称内规格可抽面（只读统计）。

输出：
  out\\信息价\\_gate\\机械仪器项_清单.csv
  out\\信息价\\_gate\\规格可抽面_统计.csv
控制台给：四类切分、剔除前后两个未命中率（并列，不覆盖）、规格可抽面。
"""
import csv
import os
import re
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
GATE = os.path.join(WS, "out", "信息价", "_gate")
SRC = os.path.join(WS, "out", "信息价", "pool_level_map_v3.csv")
rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))

DEN_TOTAL = 35361      # level_stats_v3: 分母（池 35,743 − 非材料项 382）
MISS = 25386           # level_stats_v3: 未命中行

# ── 1) 机械/仪器 判据（两类证据：单位是台班/台/部；或名称是仪表机械词） ──
MACH_UNITS = {"台班", "台", "部", "台时", "台日"}
KW_MACH = ("分析仪", "示波", "记录仪", "测试仪", "测量仪", "全站仪", "水准仪", "经纬仪",
           "电焊机", "焊机", "压缩机", "起重机", "搅拌机", "振捣", "卷扬机", "载重汽车",
           "自卸汽车", "平板拖车", "剪板机", "顶管设备", "钻机", "空压机", "发电机",
           "水泵", "试验机", "探伤", "检测仪", "测温仪", "流量计", "压力表")
COUNT_UNITS = {"个", "件", "块", "根", "卷", "只", "套", "副", "片", "张", "条", "座",
               "樘", "支", "组", "对", "把", "扇"}
DIM_UNITS = {"kg", "t", "g", "m3", "m2", "m", "L", "ml", "km", "mm"}


def cls(r):
    u = (r.get("unit") or "").strip()
    nm = r.get("name") or ""
    if u in MACH_UNITS or any(k in nm for k in KW_MACH):
        return "机械/仪器项"
    if u in COUNT_UNITS:
        return "计数单位（需规格推导）"
    if u in DIM_UNITS:
        return "量纲单位（可登记）"
    return "其他"


um = [r for r in rows if r["category"] == "单位不可换算"]
split = Counter(cls(r) for r in um)
print("== 单位不可换算 %d 行按单位实质切分 ==" % len(um))
for k, v in split.most_common():
    print("  %-18s %5d  (%.1f%%)" % (k, v, 100.0 * v / len(um)))

mach = [r for r in um if cls(r) == "机械/仪器项"]
print("\n  机械/仪器 样例 10：")
for r in mach[:10]:
    print("    [%s] %s  单位=%s" % (r["family"][:14], r["name"][:34], r["unit"]))
print("  台班类占比：%d / %d" % (sum(1 for r in mach if (r["unit"] or "") == "台班"), len(mach)))

print("\n== 剔除机械/仪器后的两个未命中率（并列，不覆盖旧数） ==")
print("  旧：%d / %d = %.2f%%" % (MISS, DEN_TOTAL, 100.0 * MISS / DEN_TOTAL))
new_miss, new_den = MISS - len(mach), DEN_TOTAL - len(mach)
print("  新：%d / %d = %.2f%%   （分母 −%d、分子 −%d，取价能力未变）"
      % (new_miss, new_den, 100.0 * new_miss / new_den, len(mach), len(mach)))

# ── 2) 名称内规格可抽面 ──
PAT = {
    "尺寸 x/×/*": re.compile(r"\d+(?:\.\d+)?\s*[x×*]\s*\d+"),
    "直径 Φ/D": re.compile(r"[Φφϕ⌀Ø]\s*\d+|\bD\s*\d{2,}"),
    "公称 DN": re.compile(r"\bDN\s*\d+", re.I),
    "厚度 δ/mm": re.compile(r"δ\s*=?\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*mm", re.I),
    "规格号 #/级": re.compile(r"\d+#|C\d{2}\b|M\d+(?:\.\d+)?"),
}
hit_rows = Counter()
any_hit = 0
cat_any = Counter()
for r in rows:
    nm = (r.get("name") or "") + " " + (r.get("spec") or "")
    hit = False
    for k, p in PAT.items():
        if p.search(nm):
            hit_rows[k] += 1
            hit = True
    if hit:
        any_hit += 1
        cat_any[r["category"] or "<已命中>"] += 1

print("\n== 名称/规格里可抽尺寸形态的行（全池 %d） ==" % len(rows))
for k, v in hit_rows.most_common():
    print("  %-14s %6d  (%.1f%%)" % (k, v, 100.0 * v / len(rows)))
print("  至少命中一种形态：%6d  (%.1f%%)" % (any_hit, 100.0 * any_hit / len(rows)))
print("  这些行在匹配结果里的分布：")
for k, v in cat_any.most_common():
    print("    %-18s %5d" % (k, v))

out1 = os.path.join(GATE, "机械仪器项_清单.csv")
with open(out1, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["member_code", "name", "spec", "unit", "family", "level", "category", "实情"])
    for r in mach:
        w.writerow([r["member_code"], r["name"], r["spec"], r["unit"], r["family"],
                    r["level"], r["category"], cls(r)])
print("\n-> %s (%d 行)" % (out1, len(mach)))

out2 = os.path.join(GATE, "规格可抽面_统计.csv")
with open(out2, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["口径", "行数", "占全池", "说明"])
    for k, v in hit_rows.most_common():
        w.writerow([k, v, "%.1f%%" % (100.0 * v / len(rows)), "名称或 spec 中出现该形态"])
    w.writerow(["至少命中一种", any_hit, "%.1f%%" % (100.0 * any_hit / len(rows)), "规格可抽面"])
    w.writerow(["spec 列非空", sum(1 for r in rows if (r.get("spec") or "").strip()), "", ""])
print("-> %s" % out2)
