# -*- coding: utf-8 -*-
"""探：库内 city 值分布 + 若干 L4 页的邻页证据。"""
import csv, os, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
con = sqlite3.connect(DB)
print("== 2021 city 值分布（前 25）==")
for c, n in con.execute("""select city,count(*) from info_price where issue like '2021%'
        group by city order by 2 desc limit 25"""):
    print("  %-14s %6d" % (repr(c), n))
con.close()

rows = list(csv.DictReader(open(os.path.join(GATE, "L3L4_页序城市推断.csv"), encoding="utf-8-sig")))
print("\nCSV 行数 %d" % len(rows))
for r in rows[:6] + rows[100:103] + rows[-3:]:
    print("%s p%-4s %s | %s" % (r["期次"], r["页"], r["前后一致"], r["依据"]))
