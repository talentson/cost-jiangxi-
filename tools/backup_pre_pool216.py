# -*- coding: utf-8 -*-
"""池 216 重出前的回滚锚点（新锚点 _pre_pool216_20261114，带 sha256 清单）。"""
import hashlib
import os
import shutil

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "out")
GATE = os.path.join(WS, "out", "信息价", "_gate")
BAK = os.path.join(OUT, "_pre_pool216_20261114")
os.makedirs(BAK, exist_ok=True)

FILES = [
    (OUT, "表-05_主要材料及价差_合盛路.xlsx"),
    (OUT, "表-05_主要材料及价差_合盛路.ods"),
    (OUT, "表-05_主要材料及价差_合盛路.json"),
    (OUT, "表-05_未匹配材料_合盛路.csv"),
    (GATE, "表05_合盛路_未覆盖五档.json"),
    (GATE, "表05_合盛路_五个数.json"),
    (os.path.join(WS, "out", "reports"), "表05_合盛路_五个数_20261111.md"),
]
man = []
for src_dir, name in FILES:
    src = os.path.join(src_dir, name)
    if not os.path.isfile(src):
        print("SKIP 缺件", name)
        continue
    dst = os.path.join(BAK, name)
    shutil.copy2(src, dst)
    man.append("%s  %10d  %s" % (hashlib.sha256(open(dst, "rb").read()).hexdigest(),
                                os.path.getsize(dst), name))
    print("备份", name)

with open(os.path.join(BAK, "MANIFEST.sha256"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write("# 池 216 重出前的回滚锚点｜2026-11-14\n# 格式：sha256  字节数  文件名\n")
    fh.write("\n".join(man) + "\n")
with open(os.path.join(BAK, "README.md"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write("# 回滚锚点：池 216 重出之前（176 口径）\n\n"
             "- 内容：正式件 xlsx/ods/json、未匹配附表、五档 JSON、五个数 JSON、五个数 md，共 %d 件。\n"
             "- 用途：若 216 重出后需回滚，按本目录覆盖回 `out\\`、`out\\信息价\\_gate\\`、`out\\reports\\`。\n"
             "- 口径差异：176（可用 166 / 不可用 10）→ 216（可用 194 / 不可用 22）；"
             "命中 9/74 = 12.162%、CITY 893,181.55、PROVINCE 0.00 两版相同；"
             "五档分布变化：归属不符 4→2、无市本级价 6→8、单位跨量纲 4→2、品目不同 38→40。\n" % len(man))
print("锚点", BAK, "件数", len(man))
