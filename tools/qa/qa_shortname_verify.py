# -*- coding: utf-8 -*-
"""两件事的独立复算（计价测试 2026-11-13，Chief 派）。

A. 池级短名剔除前后（我从 pool_level_map_v3.csv 自己算）
B. 13 本表-05 的「可算行」是否全部有出处、有没有短名命中

注：13 路覆盖率（2,362 行）的 city_hit/province_hit 前后值**算不出来**——
`out\\信息价\\_gate\\` 只有汇总，没有逐行匹配明细；缺它就重算覆盖率等于猜。
本脚本只报能算的，缺什么明确写出来。
"""

import glob
import io
import json
import os
from collections import Counter

WS = r"D:\dsh\计价软件"
POOL = os.path.join(WS, "out", "信息价", "pool_level_map_v3.csv")
SHORT = os.path.join(WS, "out", "信息价", "_gate", "短名假匹配_清单.csv")
V5 = os.path.join(WS, "out", "信息价", "_gate", "level_stats_v5_短名剔除.json")
T05 = os.path.join(WS, "out", "projects", "real")
UTIL = {"电", "水", "天然气", "煤气"}


def read_csv(p):
    import csv
    return list(csv.DictReader(io.open(p, encoding="utf-8-sig", newline="")))


def part_a():
    rows = read_csv(POOL)
    total = len(rows)
    lvl1 = [r for r in rows if (r.get("level") or "").strip() == "1"]
    print("A. 池级短名剔除（我从 %d 行自己算）" % total)
    print("   level1（已匹配）       %d" % len(lvl1))
    short = [r for r in lvl1 if len((r.get("info_name") or "").strip()) <= 2]
    print("   其中 info_name 长度≤2  %d（%.1f%%）" % (len(short), 100.0 * len(short) / max(1, len(lvl1))))
    nm = Counter((r.get("info_name") or "").strip() for r in short)
    print("   短名 TOP：%s" % nm.most_common(8))
    # 合法性判据（Chief）：公用事业价只可命中 kW·h / m3 同量纲行；同词命中（名称==info_name）合法
    legal_util = [r for r in short
                  if (r.get("info_name") or "").strip() in UTIL
                  and (r.get("unit") or "").strip().lower().replace("·", "").replace("kwh", "kwh")
                  in ("kwh", "m3", "m³", "度")]
    legal_same = [r for r in short
                  if (r.get("name") or "").strip() == (r.get("info_name") or "").strip()]
    legal = {id(r) for r in legal_util} | {id(r) for r in legal_same}
    cut = [r for r in short if id(r) not in legal]
    print("   合法保留：公用事业同量纲 %d + 同词命中 %d = %d"
          % (len(legal_util), len(legal_same), len(legal_util) + len(legal_same)))
    print("   应剔除 %d" % len(cut))
    new_lvl1 = len(lvl1) - len(cut)
    denom = 35361
    print("   剔除后 level1 = %d；未命中率 %.3f%% → %.3f%%（分母不变）"
          % (new_lvl1, 100.0 * (denom - len(lvl1)) / denom, 100.0 * (denom - new_lvl1) / denom))
    if os.path.exists(V5):
        v5 = json.load(io.open(V5, encoding="utf-8"))
        print("   数据侧 v5 自报：旧 %s / 新 %s / 剔除 %s / 合法 %s —— %s"
              % (v5["level1_旧"], v5["level1_新"], v5["剔除行数"], v5["合法保留"],
                 "一致" if (v5["level1_旧"] == len(lvl1) and v5["剔除行数"] == len(cut)
                           and v5["level1_新"] == new_lvl1) else "**不一致，需对齐口径**"))
    else:
        print("   未找到 level_stats_v5_短名剔除.json")
    return len(lvl1), len(cut), new_lvl1


def part_b():
    print("\nB. 13 本表-05「可算行」出处与短名（排除 _LIMITED验证 / _通用性验证 副本）")
    files = sorted(glob.glob(os.path.join(T05, "白改黑-*", "out", "表-05_主要材料及价差_*.json")))
    files = [p for p in files if ("LIMITED验证" not in p and "通用性验证" not in p)]
    tot = short_hit = lvl_line = lvl_file = lvl_none = 0
    per = []
    for p in files:
        try:
            d = json.load(io.open(p, encoding="utf-8"))
        except Exception:
            continue
        rows = [r for r in d.get("行", []) if (r.get("status") or "") == "可算"]
        if not rows:
            continue
        n = len(rows)
        sh = [r for r in rows if len(str(r.get("info_name") or r.get("info_price") or "").strip()) <= 2]
        line = [r for r in rows if str(r.get("source_id") or "").strip()]
        fileonly = [r for r in rows if not str(r.get("source_id") or "").strip()
                    and str(r.get("info_source") or "").strip()]
        none_ = [r for r in rows if not str(r.get("source_id") or "").strip()
                 and not str(r.get("info_source") or "").strip()]
        tot += n
        short_hit += len(sh)
        lvl_line += len(line)
        lvl_file += len(fileonly)
        lvl_none += len(none_)
        road = os.path.basename(os.path.dirname(os.path.dirname(p))).replace("白改黑-", "")
        per.append((road, n, len(sh), len(line), len(fileonly), len(none_)))
    for r in per:
        print("   %-12s 可算 %3d  短名 %d  行级出处(source_id) %d  仅文件级 %d  无出处 %d" % r)
    print("   合计：可算行 %d，短名命中 %d；出处分级：行级 %d / 仅文件级 %d / 无 %d"
          % (tot, short_hit, lvl_line, lvl_file, lvl_none))
    return tot, short_hit, lvl_line, lvl_file, lvl_none


if __name__ == "__main__":
    part_a()
    part_b()
