# -*- coding: utf-8 -*-
"""T-20261118-002 收口核对：只读检查，不改任何文件（回执由单独脚本写）。"""
import io
import os
import re
import sqlite3
import subprocess
import sys

WS = r"D:\dsh\计价软件"
TASK = r"D:\dsh\AI-Agent协同组\调度\inbox\jijianyinqing\T-20261118-002.md"


def rd(p):
    return io.open(p, encoding="utf-8", errors="replace").read()


print("=" * 70)
print("任务单存在：", os.path.isfile(TASK))
t = rd(TASK)
print("任务单字符数：", len(t))
print("首行：", t.splitlines()[0] if t else "")
print("=" * 70)

# ① price_std17_project
pricing = os.path.join(WS, "tools", "engine", "pricing.py")
src = rd(pricing)
print("pricing.py 行数：", len(src.splitlines()))
i = src.find("def price_std17_project")
print("\n[①] def 位置：", src[:i].count("\n") + 1 if i >= 0 else "未找到")
if i >= 0:
    seg = src[i:i + 4000]
    print(seg[:2600])
    print("---- 该函数内 status/待核实/可用 出现 ----")
    for ln, line in enumerate(seg.splitlines(), 1):
        if ("status" in line) or ("待核实" in line) or ("可用" in line):
            print("  +%d: %s" % (ln, line.strip()[:120]))

# ② composed_fee_2017
cli = os.path.join(WS, "tools", "cli.py")
cs = rd(cli)
j = cs.find("composed_fee_2017")
print("\n[②] composed_fee_2017 位置行：", cs[:j].count("\n") + 1 if j >= 0 else "未找到")
if j >= 0:
    seg = cs[max(0, j - 2500):j + 2500]
    for line in seg.splitlines():
        if any(k in line for k in ("std17_item_v2", "OCR", "待核实", "官方", "审定", "composed_fee_2017")):
            print("   ", line.strip()[:140])

# ③ 方案文档
doc = os.path.join(WS, "docs", "superpowers", "plans", "2017-official-ingest-schema.md")
print("\n[③] 方案文档存在：", os.path.isfile(doc))
if os.path.isfile(doc):
    d = rd(doc)
    print("   行数：", len(d.splitlines()))
    for kw in ("字段", "来源", "待核实", "已核对", "norm_item", "未装数", "设计"):
        print("   关键词 %-8s 出现 %d 次" % (kw, d.count(kw)))
    print("   ---- 含上述关键词的行（前 30）----")
    n = 0
    for ln, line in enumerate(d.splitlines(), 1):
        if any(k in line for k in ("字段", "来源标记", "待核实", "已核对", "norm_item", "未装数")):
            print("   %d: %s" % (ln, line.strip()[:120]))
            n += 1
            if n >= 30:
                break

# ④ 库位一致性
print("\n[④] 库位实测")
for db in (os.path.join(WS, "out", "sjms_quota.sqlite"), os.path.join(WS, "out", "gld.sqlite")):
    print("  --", db, "存在:", os.path.isfile(db))
    if not os.path.isfile(db):
        continue
    con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    tabs = [r[0] for r in con.execute(
        "select name from sqlite_master where type='table' and name like 'std17%' order by name")]
    print("     std17_* 表:", tabs)
    for t2 in tabs:
        n = con.execute("select count(*) from %s" % t2).fetchone()[0]
        print("       %-16s %d 行" % (t2, n))
    con.close()
