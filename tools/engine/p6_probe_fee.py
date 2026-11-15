# -*- coding: utf-8 -*-
"""探针：2017 取费程序 CSV 的结构（程序怎么编号、专业/计税怎么编码）+ jx_v2 里费用程序表现状。"""
import csv
import json
import os
import sqlite3
import sys
from collections import Counter

ROOT = r"D:\dsh\计价软件"
CSV = os.path.join(ROOT, "out", "取费程序_江西2017.csv")
DB = os.path.join(ROOT, "out", "engine", "jx_v2.sqlite")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
print("rows:", len(rows))
print("tables:", Counter(r["__table"] for r in rows))
files = sorted({r["__file"] for r in rows})
print("distinct __file:", len(files))
parts = Counter()
for f in files:
    for i, seg in enumerate(f.split("__")):
        parts[(i, seg)] += 1
for k, v in sorted(parts.items()):
    print("  part[%d] %-40s %d" % (k[0], k[1], v))
print("\n--- sample __file ---")
for f in files[:12]:
    print("  ", f)
print("\n--- CostCode/Description 样例（第一个程序）---")
for r in rows:
    if r["__file"] == files[0]:
        print("   %-6s %-10s %-40s %-30s %s" % (
            r["CostCode"], r["SequenceNo"], r["Description"],
            r["BaseAmountRemark"][:28], r["CostRatio"]))
print("\n--- jx_v2 费用程序表 ---")
con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table' order by name")]
print("tables:", tabs)
for t in tabs:
    if "fee" in t or "rate" in t or "program" in t:
        cols = [d[1] for d in con.execute("pragma table_info(%s)" % t)]
        n = con.execute("select count(*) from %s" % t).fetchone()[0]
        print("##", t, n, cols)
        for r in con.execute("select * from %s limit 3" % t):
            print("   ", r)
print("\n--- 2004 文件是否已到 ---")
p2004 = os.path.join(ROOT, "out", "取费程序_江西2004.csv")
print("exists:", os.path.exists(p2004))
if os.path.exists(p2004):
    print("bytes:", os.path.getsize(p2004))
    r2 = list(csv.DictReader(open(p2004, encoding="utf-8-sig")))
    print("rows:", len(r2), "distinct __file:", len({x["__file"] for x in r2}))
    print("head:", list(r2[0].keys())[:8] if r2 else None)
