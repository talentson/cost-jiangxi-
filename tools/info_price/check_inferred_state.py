# -*- coding: utf-8 -*-
"""核实 INFERRED_PENDING 2,045 行的真实可用状态与分布（事实表称「可用但未核」）。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\信息价\info_price.sqlite?mode=ro", uri=True)
c = con.cursor()
c.execute("""select usable, count(*) from info_price where review_flag='INFERRED_PENDING' group by 1""")
print("INFERRED_PENDING × usable:", c.fetchall())
c.execute("""select unit_status, count(*) from info_price where review_flag='INFERRED_PENDING' group by 1""")
print("INFERRED_PENDING × unit_status:", c.fetchall())
c.execute("""select ifnull(suspect_reason,'(null)'), count(*) from info_price
where review_flag='INFERRED_PENDING' group by 1 order by 2 desc""")
print("\nINFERRED_PENDING × suspect_reason:")
for r in c.fetchall():
    print("  ", r)
c.execute("""select period, count(*) from info_price where review_flag='INFERRED_PENDING'
group by 1 order by 2 desc""")
print("\n按期:", c.fetchall())
c.execute("""select id,period,page,name,unit,price,usable,unit_src,review_flag from info_price
where review_flag='INFERRED_PENDING' limit 5""")
print("\n样例:")
for r in c.fetchall():
    print("  ", r)
con.close()
