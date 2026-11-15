# -*- coding: utf-8 -*-
"""砼类 m²→m3（按页同页同名单位分布作证据）：
   p139 25/p86 16/p72 2/p71 1 = 44 行，同页同名主体为 m3、价格量级仅在 m3 下成立 -> 改
   p88 1/p188 1 = 2 行，同页无对照 -> 不动，标口径待核实
   只改 unit，原值写 unit_fix，usable 不动。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con=sqlite3.connect(DB); cur=con.cursor()
FIX_PAGES=(139,86,72,71)
tot=0
for p in FIX_PAGES:
    rows=cur.execute("""select id,name,spec from info_price where issue='2021-06' and page=? and unit='m²'
        and name like '%砼%'""",(p,)).fetchall()
    for iid,nm,sp in rows:
        sib=cur.execute("""select unit,count(*) from info_price where issue='2021-06' and page=? and name=?
            group by unit order by 2 desc""",(p,nm)).fetchall()
        ev="p%s 同页同名单位分布 %s，取主体 m3"%(p, "/".join("%s:%d"%(u,c) for u,c in sib))
        cur.execute("""update info_price set unit='m3', unit_fix=?, struct_suspect=1,
            struct_reason='COLUMN_SHIFT' where id=?""",(ev,iid))
        tot+=1
con.commit()
print("已改 %d 行（p%s）"%(tot,FIX_PAGES))
print("\n未改（同页无对照）：")
for r in cur.execute("""select id,name,spec,unit,price,city,page from info_price
    where issue='2021-06' and unit='m²' and name like '%砼%'"""):
    cur.execute("""update info_price set spec_note=ifnull(spec_note,'')||'；单位 m² 待核实：同页无 m3 对照'
        where id=?""",(r[0],))
    print("   id=%s %s %r %s %s %s p%s"%r)
con.commit()
n=cur.execute("select count(*) from info_price where issue='2021-06' and name like '%砼%' and unit='m²'").fetchone()[0]
print("\n复核：砼类 m² 剩余 %d 行"%n)
