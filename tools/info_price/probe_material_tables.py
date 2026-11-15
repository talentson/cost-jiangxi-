# -*- coding: utf-8 -*-
"""查白改黑 project.db 里材料相关的表与列，供「白改黑覆盖率」计算。
用法：python probe_material_tables.py"""
import sqlite3, os, sys
sys.stdout.reconfigure(encoding="utf-8")
ROOT = r"D:\dsh\计价软件\out\projects\real"
db = os.path.join(ROOT, "白改黑-合盛路", "project.db")
con = sqlite3.connect(db)
tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table' order by name")]
print("表:", tabs)
for t in tabs:
    cols = [c[1] for c in con.execute('pragma table_info("%s")' % t)]
    n = con.execute('select count(*) from "%s"' % t).fetchone()[0]
    hit = [c for c in cols if any(k in c.lower() for k in ("material", "name", "spec", "unit", "price", "code"))]
    print("%-22s %6d  列=%s" % (t, n, cols if len(cols) <= 12 else cols[:12]))
