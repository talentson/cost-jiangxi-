# -*- coding: utf-8 -*-
import os, sqlite3
p = r"D:\dsh\计价软件\out\gld_derived.sqlite"
print("size", os.path.getsize(p))
con = sqlite3.connect(p)
c = con.cursor()
for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
    n = c.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
    print("%-28s %d" % (t, n))
print("real_road_check roads:", [r[0] for r in c.execute("SELECT DISTINCT road FROM real_road_check")])
con.close()
