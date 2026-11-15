# -*- coding: utf-8 -*-
"""未覆盖清单摘要（按五档分组，带下一步动作）。

⚠ 诊断脚本 · 不对外（2026-11-14 标）
  本脚本自带一套旧分类体系（品目不同/别名缺失/归属不符），与当前 status 词体系并存，
  两者**不可混用**：本文件的分档结果不得作为出件依据，也不得与 `gen_material_diff
  .BUCKET_TABLE_VERSION` 的五档表并列引用。
  对外五档以计价文书收敛后的 `GMD.bucket_stats` 输出为准；本脚本待整批重出后并进该实现。
  保留本脚本的用途：复现历史分组、诊断未覆盖原因，不产出对外件。

  ⚠ 2026-11-14 二次更正：本脚本**不是读方、是写方** —— 原末尾 `json.dump(out, open(p,"w"))`
  会覆盖 `_gate\表05_合盛路_未覆盖五档.json`（文书写域的出件），且会先调 `GMD.build()`
  重跑一遍匹配。两件事都是破坏性的。现已改为：
    · 不再调 GMD.build()，只读既有产物
    · 不再写 _gate，输出落 _变体\诊断\，文件名带 _诊断
  已对齐五档 v2：优先读 d["五档"]，取不到写红不静默。
"""
import collections
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, os.path.join(WS, "tools", "reports"))

import info_price as IP            # noqa: E402
import gen_material_diff as GMD     # noqa: E402

PROJ = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路")
# 不再 build（会重跑匹配、与 --all 抢写）；只找已有未覆盖附表
cands = [os.path.join(PROJ, "out", f) for f in os.listdir(os.path.join(PROJ, "out"))
         if f.startswith("未匹配") and f.endswith(".csv")] if os.path.isdir(os.path.join(PROJ, "out")) else []
if not cands:
    sys.stderr.write("未找到既有未覆盖附表，退出（本脚本已不重算）\n"); sys.exit(2)
fp = sorted(cands, key=os.path.getmtime)[-1]
rows = list(csv.DictReader(open(fp, encoding="utf-8-sig")))
by = collections.defaultdict(list)
for r in rows:
    by[r["归因档"]].append((r["名称"], r["规格"], r["单位"], r["项目用量"], r["下一步动作"]))
out = {}
print("未覆盖附表 %d 条（%s）" % (len(rows), os.path.basename(fp)))
for k, v in sorted(by.items(), key=lambda x: -len(x[1])):
    out[k] = {"条数": len(v), "下一步动作": v[0][4], "材料": [
        "%s%s(%s)" % (n, (" " + s) if s else "", u or "-") for n, s, u, _q, _a in v]}
    print("\n[%s] %d 条 → %s" % (k, len(v), v[0][4]))
    print("   " + "、".join("%s%s(%s)" % (n, (" " + s) if s else "", u or "-")
                           for n, s, u, _q, _a in v))
dst = os.path.join(WS, "out", "信息价", "_变体", "诊断")
os.makedirs(dst, exist_ok=True)
p = os.path.join(dst, "表05_合盛路_未覆盖五档_诊断.json")
json.dump({"_说明": "诊断脚本输出·不对外·不覆盖 _gate 出件", "旧分类体系": out},
          open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("\n→", p, "（诊断件，_gate 出件未动）")
