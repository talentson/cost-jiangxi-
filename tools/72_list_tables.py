# -*- coding: utf-8 -*-
"""列 gld.sqlite / jiangxi_bq.db / jiangxi.sqlite 现有表与行数（只读）。"""
import sqlite3, os

for db in (r"D:\dsh\计价软件\out\gld.sqlite", r"D:\dsh\计价软件\out\jiangxi_bq.db",
           r"D:\dsh\计价软件\out\jiangxi.sqlite"):
    print('\n===', os.path.basename(db), '%.1f MB' % (os.path.getsize(db) / 1048576))
    con = sqlite3.connect('file:%s?mode=ro' % db.replace('\\', '/'), uri=True)
    for name, typ in con.execute("SELECT name,type FROM sqlite_master WHERE type IN ('table','view') ORDER BY name"):
        try:
            n = con.execute('SELECT COUNT(*) FROM "%s"' % name).fetchone()[0]
        except Exception:
            n = '?'
        print('  %-30s %-5s %s' % (name, typ, n))
    con.close()
