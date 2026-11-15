# -*- coding: utf-8 -*-
"""只读核查 jx_v2.sqlite 的 quota_conversion / conversion_coverage：覆盖率是靠什么键算出来的。"""
import os, sqlite3

DB = r"D:\dsh\计价软件\out\engine\jx_v2.sqlite"
con = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
c = con.cursor()
print("大小 = %d B" % os.path.getsize(DB))
print("表 =", [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")])
print("")
for t in ["quota_conversion", "conversion_coverage", "boq_rule_candidate"]:
    try:
        cols = [r[1] for r in c.execute("PRAGMA table_info(%s)" % t)]
        n = c.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
        print("== %s  行=%d  列=%s" % (t, n, cols))
        for r in c.execute("SELECT * FROM %s LIMIT 3" % t):
            print("   ", r)
        print("")
    except Exception as e:
        print("== %s 不存在/出错: %s" % (t, e))
        print("")
con.close()
