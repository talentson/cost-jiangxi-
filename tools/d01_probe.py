# -*- coding: utf-8 -*-
"""看 D-01 补源表 CSV + 13 个 project.db 的 version_info 结构。"""
import os
import csv
import glob
import sqlite3

ROOT = r"D:\dsh\计价软件"
CSV = os.path.join(ROOT, "out", "qa", "补源_version_info_v1_20261111.csv")
print("== 补源表")
print("   存在:", os.path.exists(CSV), os.path.getsize(CSV) if os.path.exists(CSV) else "")
if os.path.exists(CSV):
    rows = list(csv.reader(open(CSV, encoding="utf-8-sig")))
    print("   行数:", len(rows), " 列:", rows[0])
    for r in rows[1:4]:
        print("   样例:", r)

print("")
print("== project.db version_info")
dbs = sorted(glob.glob(os.path.join(ROOT, "out", "projects", "real", "*", "project.db")))
print("   库数:", len(dbs))
for p in dbs[:2]:
    con = sqlite3.connect(p)
    c = con.cursor()
    tabs = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    print("")
    print("  ", os.path.basename(os.path.dirname(p)), "tables:", tabs[:12])
    if "version_info" in tabs:
        cols = [r[1] for r in c.execute("PRAGMA table_info(version_info)")]
        print("     version_info 列:", cols)
        for r in c.execute("SELECT * FROM version_info"):
            print("     行:", dict(zip(cols, r)))
    con.close()
