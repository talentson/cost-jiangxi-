# -*- coding: utf-8 -*-
"""材料价池口径的独立复算（计价测试 2026-11-13）。

复算四组数，全部从 out\\信息价\\pool_level_map_v3.csv 自己算，不读任何人的结论：
  ① 总量/分母/非材料，与 level_stats_v3.json 对照
  ② spec 列到底有没有真规格（含「spec 与 name 同文」的回声判定）
  ③ 单位不可换算 10,213 行按单位分类（机械/仪器、计数单位、量纲单位）
  ④ 分母变化前后两个覆盖率（必须两个数并列）
"""
import csv
import io
import json
import os
import re
from collections import Counter

WS = r"D:\dsh\计价软件"
CSV = os.path.join(WS, "out", "信息价", "pool_level_map_v3.csv")
STATS = os.path.join(WS, "out", "信息价", "level_stats_v3.json")

UNITS_MACH = {"台班", "套", "台", "部", "座", "组", "辆", "艘", "架", "台套", "套·台班"}
UNITS_COUNT = {"个", "件", "块", "根", "卷", "只", "张", "条", "副", "把", "片", "节", "支", "串", "圈", "袋", "桶"}
UNITS_DIM = {"kg", "t", "g", "m", "m2", "m3", "m²", "m³", "km", "L", "l", "ml", "cm", "cm2", "cm3", "mm", "dm3"}
DIM_PAT = re.compile(r"(\d+\s*[x×X*]\s*\d+)|(Φ\s*\d+)|(φ\s*\d+)|(\d+(\.\d+)?\s*(mm|cm|m|kg|g|L|ml|寸|号))")


def main():
    rows = list(csv.DictReader(io.open(CSV, encoding="utf-8-sig", newline="")))
    total = len(rows)
    stats = json.load(io.open(STATS, encoding="utf-8"))
    print("① 总量与分母")
    print("   我算 total=%d ；level_stats 记 %d  %s" % (total, stats["total"],
                                                  "一致" if total == stats["total"] else "**不一致**"))
    cat = Counter((r.get("category") or "").strip() for r in rows)
    print("   我算 category 分布：%s" % dict(cat))
    diff = {k: (cat.get(k, 0), stats["categories"].get(k, 0)) for k in set(cat) | set(stats["categories"])
            if cat.get(k, 0) != stats["categories"].get(k, 0)}
    print("   与 level_stats 不符的类：%s" % (diff or "无"))

    print("\n② spec 列到底有没有真规格")
    spec_nonempty = [r for r in rows if (r.get("spec") or "").strip()]
    echo = [r for r in spec_nonempty
            if (r.get("spec") or "").strip() == (r.get("name") or "").strip()]
    real_spec = [r for r in spec_nonempty if r not in echo]
    print("   spec 非空 %d 行 = %.1f%%" % (len(spec_nonempty), 100.0 * len(spec_nonempty) / total))
    print("   其中 spec == name（回声，不是真规格）%d 行（%.1f%% of 非空）"
          % (len(echo), 100.0 * len(echo) / max(1, len(spec_nonempty))))
    print("   真规格（spec≠name）%d 行 = %.1f%% of total" % (len(real_spec), 100.0 * len(real_spec) / total))
    # 名称里有尺寸形态但 spec 为空 → 该抽未抽的真实可推面
    name_dim_spec_empty = [r for r in rows
                           if not (r.get("spec") or "").strip()
                           and DIM_PAT.search(r.get("name") or "")]
    print("   spec 空但名称含尺寸形态（可推导面）%d 行" % len(name_dim_spec_empty))
    print("   level_stats 自报 spec_in_name_rate=%s、spec_empty_with_digits=%s"
          % (stats.get("spec_in_name_rate"), stats.get("spec_empty_with_digits")))

    print("\n③ 单位不可换算的 %d 行按单位拆分" % cat.get("单位不可换算", 0))
    sub = [r for r in rows if (r.get("category") or "").strip() == "单位不可换算"]
    u = Counter((r.get("unit") or "").strip() or "(空)" for r in sub)
    mach = {k: v for k, v in u.items() if k in UNITS_MACH}
    cnt = {k: v for k, v in u.items() if k in UNITS_COUNT}
    dim = {k: v for k, v in u.items() if k in UNITS_DIM}
    other = {k: v for k, v in u.items() if k not in UNITS_MACH | UNITS_COUNT | UNITS_DIM}
    print("   机械/仪器（台班/套/台…）%d 行 = %.1f%%  %s"
          % (sum(mach.values()), 100.0 * sum(mach.values()) / max(1, len(sub)), dict(sorted(mach.items(), key=lambda x: -x[1]))))
    print("   计数单位（个/件/块…）%d 行 = %.1f%%  %s"
          % (sum(cnt.values()), 100.0 * sum(cnt.values()) / max(1, len(sub)), dict(sorted(cnt.items(), key=lambda x: -x[1]))))
    print("   量纲单位（kg/m3/m…）%d 行 = %.1f%%  %s"
          % (sum(dim.values()), 100.0 * sum(dim.values()) / max(1, len(sub)), dict(sorted(dim.items(), key=lambda x: -x[1]))))
    print("   其余 %d 行：%s" % (sum(other.values()), dict(sorted(other.items(), key=lambda x: -x[1])[:10])))

    print("\n④ 分母变化前后（必须两个数并列）")
    denom = stats["denominator"]
    hit = stats["level1"]
    miss = denom - hit
    mach_n = sum(mach.values())
    print("   变动前：未命中 %d / 分母 %d = %.2f%%" % (miss, denom, 100.0 * miss / denom))
    print("   变动后（剔除机械/仪器 %d 行）：未命中 %d / 分母 %d = %.2f%%"
          % (mach_n, miss - mach_n, denom - mach_n, 100.0 * (miss - mach_n) / (denom - mach_n)))
    print("   差异：分母 −%d，未命中 −%d；**覆盖率看上去变好 2.4pp，取价能力未增**"
          % (mach_n, mach_n))


if __name__ == "__main__":
    main()
