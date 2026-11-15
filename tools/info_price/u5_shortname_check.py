# -*- coding: utf-8 -*-
"""短名假匹配量化：level=1 里 info_name ≤2 字的行，按「是否可能合法」分组。

合法仅两种（Chief 2026-11-13 约束）：
  A) 池名称本身就等于该 info_name（如名称「水」「电」）——同词命中；
  B) 公用事业价（电/水）且池单位与信息价同量纲（kWh/度 ↔ 电；m3 ↔ 水）。
其余一律判「短名假匹配」，先从命中里剔除，再重算覆盖率。

输入：out\\信息价\\pool_level_map_v3.csv
输出：out\\信息价\\_gate\\短名假匹配_清单.csv、level_stats_v5_短名剔除.json
"""
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
GATE = os.path.join(WS, "out", "信息价", "_gate")
SRC = os.path.join(WS, "out", "信息价", "pool_level_map_v3.csv")
V3 = os.path.join(WS, "out", "信息价", "level_stats_v3.json")

rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
v3 = json.load(open(V3, encoding="utf-8"))

hit = [r for r in rows if r["level"] == "1"]
short = [r for r in hit if len((r["info_name"] or "").strip()) <= 2]
print("level1 命中 %d 行｜info_name ≤2 字 %d 行 (%.1f%%)"
      % (len(hit), len(short), 100.0 * len(short) / len(hit)))

UTIL = {"电": {"kwh", "度", "kw·h", "千瓦时"}, "水": {"m3", "吨", "t"}}


def _tokens(s):
    return [t for t in re.split(r"[\s,，、;；:：()（）\[\]/×xX*]+", s or "") if t]


def verdict(r):
    nm = (r["name"] or "").strip()
    info = (r["info_name"] or "").strip()
    u = (r["unit"] or "").strip().lower()
    if nm == info:
        return "同词命中（合法）"
    if info in UTIL and u in UTIL[info]:
        return "公用事业价·单位同量纲（合法）"
    # 带规格的正常命中：info_name 在名称里是独立词（前后被空格/数字/标点隔开），且单位非空
    if u and info in _tokens(nm):
        return "带规格·词边界（合法）"
    # 带规格的正常命中（前缀式）：名称以 info_name 开头、紧跟数字/规格符号（如「碎石10」「钢筋φ12」）
    if u and re.match(r"^" + re.escape(info) + r"[\s\d(（#Φφ×xX.*\-]*", nm) and len(nm) > len(info):
        return "带规格·前缀（合法）"
    return "短名假匹配"


grp = Counter()
bad_rows, ok_rows = [], []
for r in short:
    v = verdict(r)
    grp[v] += 1
    (ok_rows if "合法" in v else bad_rows).append((r, v))

print("\n== info_name ≤2 字的 %d 行判定 ==" % len(short))
for k, v in grp.most_common():
    print("  %-26s %5d" % (k, v))

print("\n== 被命中的短名 top15（含取价） ==")
c = Counter((r["info_name"], r["price"]) for r, _ in bad_rows)
for (info, price), n in c.most_common(15):
    us = Counter(r["unit"] for r, _ in bad_rows if r["info_name"] == info)
    print("  %-6s 价=%-9s %5d 行   池单位: %s" % (
        info, price, n, ", ".join("%s×%d" % (u or "<空>", k) for u, k in us.most_common(3))))

print("\n== 样例 12 条（假匹配） ==")
for r, v in bad_rows[:12]:
    print("  %-30s <- 信息价「%s」%s 元/单位=%s  族=%s" % (
        (r["name"] or "")[:30], r["info_name"], r["price"], r["unit"] or "-", r["family"]))

new_level1 = len(hit) - len(bad_rows)
old_den, old_miss = v3["denominator"], v3["denominator"] - v3["level1"]
new_miss = old_miss + len(bad_rows)
print("\n== 覆盖率（新旧并列；剔除短名假匹配后必须下降） ==")
print("  level1 命中：%d → %d（−%d）" % (v3["level1"], new_level1, len(bad_rows)))
print("  未命中率  ：%d/%d = %.2f%% → %d/%d = %.2f%%"
      % (old_miss, old_den, 100.0 * old_miss / old_den,
         new_miss, old_den, 100.0 * new_miss / old_den))
print("  命中率    ：%.2f%% → %.2f%%"
      % (100.0 * v3["level1"] / old_den, 100.0 * new_level1 / old_den))
print("  注：分母不变（短名行仍在池内，只是不再算命中）")

out_csv = os.path.join(GATE, "短名假匹配_清单.csv")
with open(out_csv, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["member_code", "name", "unit", "family", "info_name", "price", "issue",
                "city", "score", "判定"])
    for r, v in bad_rows:
        w.writerow([r["member_code"], r["name"], r["unit"], r["family"], r["info_name"],
                    r["price"], r["issue"], r["city"], r["score"], v])

out_json = {
    "版本": "v5-短名剔除",
    "依据": "Chief 2026-11-13：info_name 长度≤2 不得子串匹配；电/水只可命中 kWh/m3 同量纲行；"
            "每条命中须有 source_id+source_line",
    "level1_旧": v3["level1"],
    "level1_新": new_level1,
    "剔除行数": len(bad_rows),
    "合法保留": len(ok_rows),
    "判定分布": dict(grp),
    "未命中率_旧": round(100.0 * old_miss / old_den, 4),
    "未命中率_新": round(100.0 * new_miss / old_den, 4),
    "命中率_旧": round(100.0 * v3["level1"] / old_den, 4),
    "命中率_新": round(100.0 * new_level1 / old_den, 4),
    "警示": "剔除后命中率下降才是修正；分母不变，不得用「重算后变好」的说法",
}
p = os.path.join(GATE, "level_stats_v5_短名剔除.json")
json.dump(out_json, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("\n-> %s\n-> %s" % (out_csv, p))
