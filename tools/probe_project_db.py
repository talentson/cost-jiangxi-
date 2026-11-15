# -*- coding: utf-8 -*-
"""探针：project.db 结构 + CLI 里计税/导出/报表入口。"""
import os
import sqlite3

W = r"D:\dsh\计价软件"
db = os.path.join(W, "out", "demo_project", "project.db")
con = sqlite3.connect(db)
tabs = [r[0] for r in con.execute(
    "select name from sqlite_master where type='table' order by name")]
print("tables:", tabs)
for t in tabs:
    cols = [d[1] for d in con.execute("pragma table_info(%s)" % t)]
    n = con.execute("select count(*) from %s" % t).fetchone()[0]
    print("##", t, n, cols)
    for r in con.execute("select * from %s limit 2" % t):
        print("   ", r)
con.close()

print("\n--- CLI 关键词 ---")
cli = os.path.join(W, "tools", "cli.py")
txt = open(cli, encoding="utf-8").read().splitlines()
for i, ln in enumerate(txt, 1):
    if any(k in ln for k in ("tax_method", "export", "report", "计税", "审定", "def cmd_")):
        print("%5d: %s" % (i, ln.strip()[:120]))
