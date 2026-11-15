# -*- coding: utf-8 -*-
"""清点 usable=0 的构成：哪些是「旧 MAD 误判（族分组过粗）」可以按新口径恢复。"""
import sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()
rows = [dict(r) for r in cur.execute("""
  select id,issue,name,unit,price,usable,ifnull(suspect_reason,'') sr,
         ifnull(hard_error,'') he, ifnull(suspect_flag,'') sf, ifnull(price_suspect,0) ps,
         ifnull(unit_norm,'') un
  from info_price where usable=0""")]
print("usable=0 共 %d 行" % len(rows))
c = Counter()
for r in rows:
    key = ("有硬错误" if r["he"] else
           ("原因:%s" % r["sr"] if r["sr"] else
            ("suspect_flag:%s" % r["sf"] if r["sf"] else
             ("price_suspect=1" if r["ps"] else "无任何标记"))))
    c[key] += 1
for k, v in c.most_common(20):
    print("   %-28s %6d" % (k, v))

print("\n== 无任何标记的 usable=0 样例（这些是旧口径遗留）==")
none_ = [r for r in rows if not r["he"] and not r["sr"] and not r["sf"] and not r["ps"]]
print("   共 %d 行" % len(none_))
for r in none_[:15]:
    print("   %-10s %-20s %-6s %-10s" % (r["issue"][:10], r["name"][:20], r["unit"], r["price"]))
print("   按期次：", dict(Counter(r["issue"][:7] for r in none_).most_common(8)))
con.close()
