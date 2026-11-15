# -*- coding: utf-8 -*-
"""细查 real_other：每路行数、空名称行、是否残留伪行。"""
import sqlite3

DB = r"D:\dsh\计价软件\out\gld_derived.sqlite"
con = sqlite3.connect(DB)
c = con.cursor()
for road, n in c.execute("SELECT road, COUNT(*) FROM real_other GROUP BY road ORDER BY road"):
    print("%-8s %d" % (road, n))
print("")
print("== 合盛路 real_other 全行")
for r in c.execute("SELECT seq,name,amount,settle_amount,note,page FROM real_other WHERE road='合盛路'"):
    print("   ", r)
print("")
print("== 空名称行的分布")
for r in c.execute("SELECT road,seq,amount,page FROM real_other WHERE name='' ORDER BY road LIMIT 20"):
    print("   ", r)
print("空名称行数:", c.execute("SELECT COUNT(*) FROM real_other WHERE name=''").fetchone()[0])
print("总行数:", c.execute("SELECT COUNT(*) FROM real_other").fetchone()[0])
con.close()
