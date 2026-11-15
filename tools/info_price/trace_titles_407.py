# -*- coding: utf-8 -*-
"""定位标题行 & 407.77 溯源。"""
import json, os, re, sys
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
REPAIR = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair"
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
S = 2155.0 / 842.0
ws = defaultdict(list)
for f in os.listdir(REPAIR):
    if f.endswith(".ocr.jsonl"):
        for line in open(os.path.join(REPAIR, f), encoding="utf-8"):
            d = json.loads(line)
            ws[("06", d["page"])].append((d["y0"] / S, d["x0"] / S, d["text"]))
for p in (122, 76, 77, 123, 104):
    top = sorted([w for w in ws.get(("06", p), []) if w[0] < 120], key=lambda x: (x[0], x[1]))[:14]
    print("p%-4s 顶部词：%s" % (p, [(round(y), t) for y, x, t in top]))

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
print("\n407.77 附近的标准砖：")
for r in con.execute("""select id,issue,page,seq,name,unit,price,city from info_price
        where name like '%标准砖%' and price between 380 and 440 order by issue"""):
    print("   %s %-9s p%-4s 序%-3s %-14s %-4r %-8s %s" % (r["id"], r["issue"][:9], r["page"], r["seq"],
                                                        r["name"][:14], r["unit"], r["price"], r["city"]))
print("\n任意 407.77：")
for r in con.execute("select id,issue,page,seq,name,unit,price,city from info_price where abs(price-407.77)<0.02"):
    print("   %s %-9s p%-4s 序%-3s %-14s %-4r %s %s" % (r["id"], r["issue"][:9], r["page"], r["seq"],
                                                      r["name"][:14], r["unit"], r["price"], r["city"]))
con.close()
