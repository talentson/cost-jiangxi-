# -*- coding: utf-8 -*-
"""生成 `out\\reports\\表05_合盛路_五个数.md`（现行报告）。

为什么要有这个脚本：
  旧的 `表05_合盛路_五个数_20261111.md` 是 11-11 时点的手写报告，正文里的数与现行口径不符，
  但 `tools\\selftest_crosssource.py` 第⑥条把它当**现行报告**在读、与库重算逐项比。
  一边是历史件、一边当活件用，结果就是那条判据长期红着、没人能分辨是「报告旧了」还是「数错了」。
  旧件已移至 `out\\reports\\_变体\\`（数值原样保留，不删证据）。

做法：报告正文的每个数都从 `_gate\\表05_合盛路_五个数.json`（锚件）读，锚件再自带
      依据产物 run_id / sha8 / mtime。本脚本不写字面量，改锚件即改报告。
      `selftest_crosssource.py` 指向本脚本的产物，第⑥条才真正在比「报告 == 库」。
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GATE = os.path.join(WS, "out", "信息价", "_gate", "表05_合盛路_五个数.json")
OUT = os.path.join(WS, "out", "reports", "表05_合盛路_五个数.md")

d = json.load(open(GATE, encoding="utf-8"))
five = d["五个数"]
split = d["分口径可算行"]
stat = d["匹配统计"]
gap = d["分口径价差合计"]
dep = d.get("依据产物") or {}
period = d.get("期间")
city = d.get("城市")

city_hit = split["CITY_市本级"]
prov_hit = split["PROVINCE_全省"]
need = stat["需计价行"]
hit = stat["已匹配行"]
unmatched = stat["未匹配行"]
rate = round(city_hit / need * 100, 1) if need else 0.0

buckets = [(k, v) for k, v in (d.get("五档") or {}).items()]
status_dist = d.get("状态词分布") or {}
five_total = sum(v.get("条数", 0) for _k, v in buckets)

L = []
L.append("# 表-05 合盛路 五个数（%s，%s）" % (period, city))
L.append("")
L.append("> 本件由 `tools/info_price/u72_write_t05_five_report.py` 从锚件 "
         "`out\\信息价\\_gate\\表05_合盛路_五个数.json` 生成，正文不存字面量。")
L.append("> 锚件依据：run_id %s ｜ sha8 %s ｜ mtime %s。"
         % (dep.get("run_id"), dep.get("sha8"), dep.get("mtime")))
L.append("> 与锚件不一致时以锚件为准；锚件另有 `未覆盖五档版本` 说明恒等式的世代。")
L.append("")
L.append("## 五个数")
L.append("")
L.append("| 项 | 值 |")
L.append("|---|---|")
L.append("| 表-05 可算行数 | **%d** |" % five["表05可算行数"])
L.append("| 覆盖材料种数 | **%d** |" % five["覆盖材料种数"])
L.append("| 未覆盖清单条数 | **%d** |" % five["未覆盖清单条数"])
L.append("| 换算命中条数 | **%d** |" % five["换算命中条数"])
L.append("| 市本级进池行(单位合格) | **%d** |" % five["市本级进池行(单位合格)"])
L.append("")
L.append("## 匹配率（分口径）")
L.append("")
L.append("- 市本级命中 **%d/%d = %.1f%%**" % (city_hit, need, rate))
L.append("- 全省参考 %d 条（单列，不与市本级相加）" % prov_hit)
L.append("- 需计价 %d = 可算 %d + 五档 %d；未匹配 %d" % (need, hit, five_total, unmatched))
L.append("- 价差 CITY_市本级 %s ｜ PROVINCE_全省 %s（两个桶不相加）"
         % (gap["CITY_市本级"], gap["PROVINCE_全省"]))
L.append("")
L.append("## 五档（合计 %d）" % five_total)
L.append("")
L.append("| 档 | 条数 | 下一步动作 |")
L.append("|---|---:|---|")
for k, v in buckets:
    L.append("| %s | %d | %s |" % (k, v.get("条数", 0), v.get("下一步动作", "-")))
L.append("")
L.append("## 状态词分布（未命中行）")
L.append("")
L.append("| 状态 | 条数 |")
L.append("|---|---:|")
for k, v in status_dist.items():
    L.append("| %s | %d |" % (k, v))
L.append("")
L.append("## 恒等式")
L.append("")
L.append("```")
L.append("需计价 %d = 可算 %d + 五档 %d" % (need, hit, five_total))
L.append("五档 %d = 未匹配 %d + 已命中被闸拦下 %d"
         % (five_total, unmatched, five_total - unmatched))
L.append("```")
L.append("")
L.append("> 已命中被闸拦下 = 五档合计 − 未匹配行。这一项**不是独立来源**，"
         "所以它只作等式里的余项，不单独对外引用。")
L.append("")

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("\n".join(L))

print("写入 %s（%d 行）" % (OUT, len(L)))
print("  可算 %d ｜ 覆盖种数 %d ｜ 未覆盖 %d ｜ 市本级命中 %d/%d = %.1f%% ｜ 五档 %d"
      % (five["表05可算行数"], five["覆盖材料种数"], five["未覆盖清单条数"],
         city_hit, need, rate, five_total))
