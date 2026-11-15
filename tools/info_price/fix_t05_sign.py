# -*- coding: utf-8 -*-
"""修正预案里价差的符号写法（撤前·已作废：124,785.20 − (−5.61) = 124,790.81）。"""
import os, sys
sys.stdout.reconfigure(encoding="utf-8")
from _archive_guard import guard as _t05_guard
_t05_guard("fix_t05_sign.py")
# ARCHIVED：本脚本正文含决策前作废值（13/74、12/74、124,785.20/124,790.81），仅供历史对照，不得对外引用；终态见 out\信息价\_gate\收口_表05与13行_20261113.md
p = r"D:\dsh\计价软件\out\信息价\_gate\表05修正预案_圆钉.md"
s = open(p, encoding="utf-8").read()
s = s.replace("- 圆钉该行价差合计 **−5.61**（信息价 4.96 / 定额价 5.83 / 单价差 −0.87）。",
              "- 圆钉该行价差合计 **−5.61**（信息价 4.96 / 定额价 5.83 / 单价差 −0.87）。该行是**负贡献**，撤出后全省层要加回：")
s = s.replace("- 撤出全省层后应**加回 5.61**：`PROVINCE_全省 124,785.20 + 5.61 = **124,790.81**`。",  # 作废口径，仅历史复算
              "- 写法定稿：`124,785.20 − (−5.61) = **124,790.81**`（避免被读成 124,779.59）。")  # 作废口径，仅历史复算
open(p, "w", encoding="utf-8").write(s)
print("已改符号写法：", [l.strip() for l in open(p, encoding="utf-8") if "124,790.81" in l])  # 作废口径，仅历史复算
