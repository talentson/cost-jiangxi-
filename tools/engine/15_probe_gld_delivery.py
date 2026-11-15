# -*- coding: utf-8 -*-
"""看计价数据交付的取费程序与 gld.sqlite 能直接提供什么（为真实定额对账做准备）。"""
import csv
import io
import json
import pathlib
import sqlite3
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(r"D:\dsh\计价软件")

# 1) 取费程序：有哪些程序、各多少行
rows = list(csv.DictReader(open(BASE / "out" / "取费程序_江西2017.csv", encoding="utf-8-sig")))
print("取费程序 rows:", len(rows))
files = {}
for r in rows:
    files.setdefault(r["__file"], []).append(r)
for k in sorted(files):
    print("  %-70s %d 行" % (k, len(files[k])))

# 2) 打印一个"定额计价 一般计税 建筑工程"的完整程序（若存在）
target = None
for k in files:
    if "定额计价" in k and "一般计税" in k and "建筑" in k:
        target = k
        break
if target:
    print("\n=== 程序:", target)
    for r in files[target]:
        print("  %-4s %-28s base=%-24s ratio=%-6s remark=%s" % (
            r["CostCode"], r["Description"], r["BaseAmountRemark"], r["CostRatio"], r["Remark"]))

# 3) gld.sqlite 结构
db = BASE / "out" / "gld.sqlite"
if db.exists():
    con = sqlite3.connect(str(db))
    cur = con.cursor()
    tabs = [r[0] for r in cur.execute(
        "select name from sqlite_master where type='table' order by name")]
    print("\n== gld.sqlite tables ==")
    for t in tabs:
        try:
            n = cur.execute("select count(*) from [%s]" % t).fetchone()[0]
        except Exception as e:
            n = "ERR %s" % e
        cols = [c[1] for c in cur.execute("pragma table_info([%s])" % t)]
        print("  %-28s rows=%-8s cols=%s" % (t, n, ",".join(cols)[:200]))
    con.close()
