# -*- coding: utf-8 -*-
"""短名假匹配：四类**互斥**判定（计价测试自查，Chief 指出算式不闭合）。

上一版我报了「公用事业 8 + 同词 418 + 剔除 2,121 = 2,547 ≠ 2,544」——差 3 行，
原因是 3 行**同时**属于「名称本身就是电/水」和「公用事业同量纲」，被我重复计数。
本版改成**互斥优先级**（先判命中即出类，不再进后面的类），并显式打印重叠明细。
"""
import csv
import io
import os
from collections import Counter

WS = r"D:\dsh\计价软件"
POOL = os.path.join(WS, "out", "信息价", "pool_level_map_v3.csv")
UTIL = {"电", "水", "天然气", "煤气"}
UTIL_UNITS = {"kwh", "m3", "m³", "度"}


def cls(r):
    """互斥四类，顺序即优先级。"""
    info = (r.get("info_name") or "").strip()
    name = (r.get("name") or "").strip()
    unit = (r.get("unit") or "").strip().lower().replace("·", "")
    # ① 同词命中：材料名本身就叫「电」「水」，等价于精确同名，不属撞字
    if info and name == info:
        return "同词命中（合法）"
    # ② 公用事业价 + 单位同量纲：电(1.02/kWh)、水(4.45/m³) 只可命中同量纲行
    if info in UTIL and unit in UTIL_UNITS:
        return "公用事业同量纲（合法）"
    # ③ 前缀带规格且单位非空：碎石10 / 圆钢Φ10 这类，名称前缀=info_name
    if info and name.startswith(info) and unit:
        return "前缀带规格（合法）"
    # ④ 其余一律短名假匹配
    return "短名假匹配"


def main():
    rows = list(csv.DictReader(io.open(POOL, encoding="utf-8-sig", newline="")))
    lvl1 = [r for r in rows if (r.get("level") or "").strip() == "1"]
    short = [r for r in lvl1 if len((r.get("info_name") or "").strip()) <= 2]
    print("level1 已匹配 %d；info_name 长度≤2 共 %d" % (len(lvl1), len(short)))
    c = Counter(cls(r) for r in short)
    for k in ("短名假匹配", "同词命中（合法）", "前缀带规格（合法）", "公用事业同量纲（合法）"):
        print("   %-22s %6d" % (k, c.get(k, 0)))
    tot = sum(c.values())
    print("   ———————————— 合计 %d  %s" % (tot, "闭合" if tot == len(short) else "**不闭合**"))
    # 重叠证据：旧口径里被重复计数的行
    both = [r for r in short
            if (r.get("name") or "").strip() == (r.get("info_name") or "").strip()
            and (r.get("info_name") or "").strip() in UTIL
            and (r.get("unit") or "").strip().lower().replace("·", "") in UTIL_UNITS]
    print("\n旧口径重叠行（同词 ∩ 公用事业同量纲）%d 行：" % len(both))
    for r in both:
        print("   %s | name=%s info_name=%s unit=%s price=%s"
              % (r.get("member_code"), r.get("name"), r.get("info_name"), r.get("unit"), r.get("price")))
    cut = c.get("短名假匹配", 0)
    print("\n剔除后 level1 = %d（%d − %d）；未命中率 71.791%% → %.3f%%（分母 35,361 不变）"
          % (len(lvl1) - cut, len(lvl1), cut, 100.0 * (35361 - (len(lvl1) - cut)) / 35361))


if __name__ == "__main__":
    main()
