# -*- coding: utf-8 -*-
"""核查：① gcs_export 产物与 40# 对账 ② sz2006_闭环_行解析.csv 结构与统计。"""
import os, csv, json
from collections import Counter

ROOT = r"D:\dsh\计价软件"
OUT = os.path.join(ROOT, "out")

print("== 1) out\\gcs_export")
ge = os.path.join(OUT, "gcs_export")
if os.path.isdir(ge):
    for f in sorted(os.listdir(ge)):
        p = os.path.join(ge, f)
        print("   %-52s %d B" % (f, os.path.getsize(p)))
    j = os.path.join(ge, "_对账表.csv")
    if os.path.exists(j):
        rows = list(csv.DictReader(open(j, encoding="utf-8-sig")))
        print("   对账表行数:", len(rows), " 列:", list(rows[0].keys()) if rows else "")
        for r in rows:
            if "40#基础以上建筑.gcs" in (r.get("文件") or r.get("file") or ""):
                print("   40# 命中:", r)
else:
    print("   不存在")

print("")
print("== 2) sz2006_闭环_行解析.csv")
p = os.path.join(OUT, "sjms修复", "sz2006_闭环_行解析.csv")
with open(p, encoding="utf-8-sig") as f:
    rd = csv.reader(f)
    hdr = next(rd)
    rows = list(rd)
print("   行数:", len(rows), " 列数:", len(hdr))
print("   列:", hdr)
for r in rows[:3]:
    print("   样例:", r)
print("   末行:", rows[-1] if rows else "")

print("")
print("== 3) 关键列分布")
idx = {h: i for i, h in enumerate(hdr)}
for key in ("闭环", "状态", "通过", "结果", "库", "文件"):
    if key in idx:
        c = Counter(r[idx[key]] for r in rows)
        print("   %-6s %s" % (key, dict(c.most_common(8))))
