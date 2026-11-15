# -*- coding: utf-8 -*-
"""查表-05 四条命中的库内记录 + 新归属。"""
import csv, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
c = sqlite3.connect(DB)
cols = "id,issue,page,seq,name,spec,unit,price,city,price_scope,usable,price_src"
for i in (148795, 148821, 150601):
    r = c.execute("select %s from info_price where id=?" % cols, (i,)).fetchone()
    print("id=%s | %s" % (r[0], r[1:]))
print("--- price=407.77 ---")
for r in c.execute("select %s from info_price where abs(price-407.77)<0.005" % cols):
    print("id=%s | %s" % (r[0], r[1:]))
print("--- 名称含『标准砖』且 2021 ---")
for r in c.execute("select %s from info_price where name like '%%标准砖%%' and issue like '2021%%' limit 20" % cols):
    print("id=%s | %s" % (r[0], r[1:]))
c.close()

# 新归属表
att = {}
for r in csv.DictReader(open(os.path.join(GATE, "L3L4_页序城市推断.csv"), encoding="utf-8-sig")):
    if r["期次"].startswith("2021"):
        att[(r["期次"], r["页"])] = r
print("\n--- 新归属查表 ---")
for iss, pg in [("2021-06", "76"), ("2021-06", "77"), ("2021-06", "122")]:
    r = att.get((iss, pg))
    print("%s p%s -> %s | %s | d=%s | %s" % (iss, pg, r["城市归属"], r["分节类型"], r["距离"], r["分节头标题"][:40]) if r else (iss, pg, "无"))
