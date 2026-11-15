# -*- coding: utf-8 -*-
"""数据侧旧结论产物清理：把命名/结论仍为「混口径/自相矛盾」的 CSV 归档，
写归档说明，并复核 out\\real 顶层不再有误导性文件名。"""
import os
import shutil

OUT = r"D:\dsh\计价软件\out\real"
ARC = os.path.join(OUT, "_已更正_混口径_20261110")
os.makedirs(ARC, exist_ok=True)

move = ["表04_混口径_逐本.csv", "表04_总造价自相矛盾_逐本核查.csv"]
for f in move:
    src = os.path.join(OUT, f)
    if not os.path.exists(src):
        print("  跳过（不存在）:", f)
        continue
    shutil.move(src, os.path.join(ARC, f))
    print("  归档:", f)

readme = """# 已更正归档：混口径类旧结论（2026-11-10）

本目录存放 2026-11-10 更正前、以「混口径／少计／总造价自相矛盾」定性的产物。
**数值有效，结论已撤销**，仅供留痕，不得再作为证据引用。

## 更正内容

- 表-04「七 工程总造价」= `(分部分项+措施+规费) × 1.09（税金 9%） × 0.945（下浮 5.50%）`
- `1.09 × 0.945 = 1.03005`，此前观察到的比值即来源于此
- 660.78 万不是「少计的税」，是**下浮额**（= 税基 × 0.05995）
- 13/13 本算术闭合；【费1】第 43 行表达式原文含 `*0.945`（13/13）
- 下浮系数 0.945 的合同/招标依据未取得 → 「依据待核实」

## 现行有效产物（请改引这些）

| 用途 | 文件 |
|---|---|
| 逐本复核（数据侧独立） | `out\\real\\独立复核_下浮0945_逐本.csv` |
| 逐本复核（引擎侧） | `out\\real\\engine_下浮0945_独立复核.csv` |
| 逐本验证文本 | `out\\real\\下浮系数0945_逐本验证.txt` |
| 逐本验证（原脚本产物，已改口径） | `out\\real\\表04_下浮0945_逐本.csv` |
| 登记表 | `out\\real\\下浮率登记.json` |
| 更正说明（对外正本） | `out\\交付\\2026-11-10_白改黑审核书计价格式缺陷\\更正说明_下浮系数0945_20261110.md` |

## 本目录文件

- `表04_混口径_逐本.csv` — 13 本 税基/×1.09/×0.945/表列/差额；列名含「少计」语义已过时，数值可用
- `表04_总造价自相矛盾_逐本核查.csv` — 13 本四项合计 vs 表列总造价；同一批数（差额=下浮额）
- `engine_混口径_独立复核.csv/.json` — 引擎侧同批旧产物
"""
p = os.path.join(ARC, "README_已更正.md")
open(p, "w", encoding="utf-8", newline="").write(readme)
print("  写出归档说明:", p)

print("")
print("== out\\real 顶层剩余文件名含旧结论的：")
for f in sorted(os.listdir(OUT)):
    if os.path.isfile(os.path.join(OUT, f)) and any(k in f for k in ("混口径", "自相矛盾", "少计")):
        print("  ", f)
print("  （评审_..._初稿 为 Chief 过程稿，保留；交付目录引用需其自行更新）")
