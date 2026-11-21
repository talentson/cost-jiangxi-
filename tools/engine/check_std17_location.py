# -*- coding: utf-8 -*-
"""核对 std17_* 表在哪个库（只读）。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DBS = [r"D:\dsh\计价软件\out\sjms_quota.sqlite", r"D:\dsh\计价软件\out\gld.sqlite"]
for p in DBS:
    c = sqlite3.connect("file:" + p.replace("\\", "/") + "?mode=ro", uri=True)
    tabs = [r[0] for r in c.execute("select name from sqlite_master where type='table' order by 1")]
    s = [t for t in tabs if t.startswith("std17")]
    print("%-22s 表数 %d ｜ std17_* %d 张" % (p.split("\\")[-1], len(tabs), len(s)))
    for n in s:
        print("    %-18s %d 行" % (n, c.execute('select count(*) from "%s"' % n).fetchone()[0]))
    c.close()
