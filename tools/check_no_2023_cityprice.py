# -*- coding: utf-8 -*-
"""发布包守卫：包内不得存在「未打标的 2023+ 城市价产物」。

用法：`python tools\\check_no_2023_cityprice.py [包目录，默认 release]`
判据：
  1. 包里若带 `城市列位校验.json`，2023–26 期状态必须是 `VERIFIED_WITH_QUARANTINE`
     或 `VERIFIED_WITH_QUARANTINE_LIMITED`（PENDING 期不得出件）；
  2. 包里若带 `info_price.sqlite`，必须另行登记 DATA_SHA256SUMS 并附城市列位状态（默认不该带）；
  3. 包里任何 表-05 产物，只要文件名带**期次**（2024-06 / 2024年第6期 这类），
     内容必须含「已隔离 / 待校验 / 仅作参考 / 不得作为定稿」之一，否则红。
退出码 0=PASS / 1=FAIL。
"""
import glob
import json
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "release")
if not os.path.isdir(PKG):
    PKG = HERE
bad = []

# 1 城市列位开关
reg = os.path.join(PKG, "out", "信息价", "城市列位校验.json")
if os.path.isfile(reg):
    ps = (json.load(open(reg, encoding="utf-8")).get("periods") or {})
    allow = ("VERIFIED", "VERIFIED_WITH_QUARANTINE", "VERIFIED_WITH_QUARANTINE_LIMITED")
    extra = [p for p in ps if p.startswith(("2023", "2024", "2025", "2026"))
             and str(ps[p].get("status", "")).upper() not in allow]
    print("开关文件：%d 期登记，2023+ 非放行 %d 条" % (len(ps), len(extra)))
    if extra:
        bad.append("2023+ 期次状态未放行：%s" % extra[:5])
else:
    print("未随包：城市列位校验.json（不发城市价即视为通过）")

# 2 数据底座
db = os.path.join(PKG, "out", "信息价", "info_price.sqlite")
if os.path.isfile(db):
    con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    n = con.execute("select count(distinct period) from info_price").fetchone()[0]
    con.close()
    bad.append("包里带了 info_price.sqlite（%d 期）：发行包不应带数据底座" % n)

# 3 表-05 产物打标
MARK = ("城市列位校验中", "待校验", "不得作为定稿", "不得作定稿", "已隔离", "仅作参考")
PERIOD_PAT = re.compile(r"20(?:2[3-6])[-\u5e74]\S{0,4}(?:\u6708|\d{2}|\u7b2c\s*\d+\s*\u671f)")
tabs = set()
for pat in ("**/表-05*", "**/表05*"):
    tabs |= set(glob.glob(os.path.join(PKG, pat), recursive=True))
hit = 0
for p in tabs:
    if not os.path.isfile(p):
        continue
    rel = os.path.relpath(p, PKG)
    if "template" in rel.lower() or "\u6a21\u677f" in rel or "caliber" in rel:
        continue
    if not PERIOD_PAT.search(os.path.basename(p)):
        continue
    hit += 1
    txt = ""
    if p.endswith((".json", ".csv", ".md", ".txt")):
        try:
            txt = open(p, encoding="utf-8-sig", errors="replace").read()
        except OSError:
            txt = ""
    if not any(m in txt for m in MARK):
        bad.append("期次表-05 未打标：%s" % rel)
print("包内 表-05 产物 %d 个，其中期次命中 %d 个" % (len(tabs), hit))
if bad:
    print("RELEASE_GUARD=FAIL")
    for b in bad:
        print("  -", b)
    sys.exit(1)
print("RELEASE_GUARD=PASS")
sys.exit(0)
