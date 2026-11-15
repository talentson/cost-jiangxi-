# -*- coding: utf-8 -*-
"""严格档落库前的回滚锚点：备份现行表-05 全部产物 + 五个数 md/json + sha256 清单。"""
import hashlib
import json
import os
import shutil

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "out")
BAK = os.path.join(OUT, "_pre_scope_fix_20261112")
os.makedirs(BAK, exist_ok=True)

FILES = [
    (OUT, "表-05_主要材料及价差_合盛路.xlsx"),
    (OUT, "表-05_主要材料及价差_合盛路.ods"),
    (OUT, "表-05_未匹配材料_合盛路.csv"),
    (os.path.join(WS, "out", "reports"), "表05_合盛路_五个数_20261111.md"),
    (os.path.join(WS, "out", "信息价", "_gate"), "表05_合盛路_五个数.json"),
]
man = []
for src_dir, name in FILES:
    src = os.path.join(src_dir, name)
    if not os.path.isfile(src):
        print("SKIP 缺件", src)
        continue
    dst = os.path.join(BAK, name)
    shutil.copy2(src, dst)
    h = hashlib.sha256(open(dst, "rb").read()).hexdigest()
    man.append("%s  %10d  %s" % (h, os.path.getsize(dst), name))
    print("备份", name, h[:16])

with open(os.path.join(BAK, "MANIFEST.sha256"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write("# 严格档（撤 4 条全省命中）前的回滚锚点｜2026-11-12 15:4x\n")
    fh.write("# 格式：sha256  字节数  文件名\n")
    fh.write("\n".join(man) + "\n")
with open(os.path.join(BAK, "README.md"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write("# 回滚锚点：严格档生效前\n\n"
             "- 时点：2026-11-12 15:4x，用户拍板「严格档」之前。\n"
             "- 内容：现行表-05（xlsx/ods）、未匹配附表、五个数 md/json，共 %d 件。\n"
             "- 用途：若严格档（撤 4 条全省命中）出问题，按本目录文件覆盖回 `out\\` 与 `out\\reports\\`、"
             "`out\\信息价\\_gate\\`，并用 `MANIFEST.sha256` 校验。\n"
             "- 严格档要点：命中 9/74 = 12.162%%，全省 0/74 = 0%%，CITY 893,181.55 不变，"
             "PROVINCE 0.00，未覆盖 61，五档 65（新增「归属不符」4 条）。\n" % len(man))
print("锚点目录", BAK, "件数", len(man))
