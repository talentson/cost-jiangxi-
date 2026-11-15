# -*- coding: utf-8 -*-
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\信息价\info_price.sqlite?mode=ro", uri=True)
c = con.cursor()
c.execute("select unit_status, usable, count(*) from info_price group by 1,2 order by 3 desc")
print("unit_status × usable:")
for r in c.fetchall():
    print("  ", r)
c.execute("select review_flag, count(*) from info_price where review_flag is not null group by 1")
print("\nreview_flag:", c.fetchall())
c.execute("select unit_src, count(*) from info_price where unit_src is not null and unit_src<>'' group by 1")
print("unit_src:", c.fetchall())
con.close()
