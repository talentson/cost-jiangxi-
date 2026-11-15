# -*- coding: utf-8 -*-
import sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
cur = con.cursor()
print("== conflict_flag 分布 ==")
for r in cur.execute("select ifnull(conflict_flag,'(空)') k,count(*) c from info_price group by k order by c desc limit 12"):
    print("   %-30s %d" % (r["k"], r["c"]))
print("\n== price_scope 分布 ==")
for r in cur.execute("select ifnull(price_scope,'(空)') k,count(*) c from info_price group by k order by c desc"):
    print("   %-24s %d" % (r["k"], r["c"]))
print("\n== 含『详见』注记的行（引用占位）==")
n = cur.execute("select count(*) from info_price where name like '%详见%'").fetchone()[0]
print("   name 含详见：%d" % n)
print("\n== suspect_reason 分布 ==")
for r in cur.execute("select ifnull(suspect_reason,'(空)') k,count(*) c from info_price group by k order by c desc limit 10"):
    print("   %-30s %d" % (r["k"], r["c"]))
con.close()
