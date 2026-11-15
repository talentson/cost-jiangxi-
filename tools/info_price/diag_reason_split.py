# -*- coding: utf-8 -*-
"""列出每期 usable=0 行的原因分布，找互斥断言对不上的那些行。"""
import sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
c = sqlite3.connect(DB)
cur = c.cursor()
print("2021-04 原因分布：")
for k, v in cur.execute("""select case when ifnull(hard_error,'')<>'' then 'HARD' else ifnull(suspect_reason,'(空)') end k,
                                  count(*) from info_price where period='2021-04' and usable=0 group by k order by 2 desc"""):
    print("   %-28s %d" % (k, v))
print("\n全库 原因分布：")
for k, v in cur.execute("""select case when ifnull(hard_error,'')<>'' then 'HARD' else ifnull(suspect_reason,'(空)') end k,
                                  count(*) from info_price where usable=0 group by k order by 2 desc"""):
    print("   %-28s %d" % (k, v))
c.close()
