# -*- coding: utf-8 -*-
"""① v10 加档1b「组归属」（city_parent 唯一即该市），页标题城市留空，另开所属组/组归属依据
   ② 库：p70/p191 的 city 与 price_scope 同一条 SQL 改（防半改行），改后回查半改行=0"""
import csv, os, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"; G=os.path.join(B,r"out\信息价\_gate")
rows=list(csv.DictReader(open(os.path.join(G,"L3L4_列名城市映射_v9.csv"),encoding="utf-8-sig")))
con=sqlite3.connect(os.path.join(B,r"out\信息价\info_price.sqlite")); cur=con.cursor()
for r in rows:
    r.setdefault("所属组",""); r.setdefault("组归属依据","")
    if r["证据档位"].startswith("3"):
        pg=r["页"]
        par=cur.execute("""select group_concat(distinct ifnull(city_parent,'')) from info_price
            where issue='2021-06' and page=? and ifnull(city_parent,'')<>''""",(pg,)).fetchone()[0] or ""
        ps=[x for x in par.split(",") if x]
        if len(ps)==1:
            r["证据档位"]="1b组归属·城市父级唯一"; r["可作证据"]="是（组归属，非页标题）"
            r["所属组"]=ps[0]; r["组归属依据"]="该页 city_parent 唯一=%s"%ps[0]
p10=os.path.join(G,"L3L4_列名城市映射_v10.csv")
with open(p10,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
c=Counter(r["证据档位"] for r in rows)
print("v10 档位分布：",dict(c))
t3=[r for r in rows if r["证据档位"].startswith("3")]
print("档3 剩余 %d 页 / %d 行"%(len(t3),sum(int(r["行数"]) for r in t3)))
print("档1b 页：",[(r["页"],r["所属组"],r["行数"]) for r in rows if r["证据档位"].startswith("1b")])
# ② 改库
before=dict(cur.execute("select ifnull(usable,1),count(*) from info_price group by 1").fetchall())
plan=[("70","南昌"),("191","赣州")]
for pg,city in plan:
    n=cur.execute("""update info_price set city=?, price_scope='CITY_市本级',
        city_fix_note='TITLE_p'+? where issue='2021-06' and page=?""",(city,pg,pg)).rowcount
    print("   p%s -> %s：%d 行（city 与 price_scope 同一条 SQL）"%(pg,city,n))
con.commit()
after=dict(cur.execute("select ifnull(usable,1),count(*) from info_price group by 1").fetchall())
print("usable 改前 %s ｜ 改后 %s ｜ %s"%(before,after,"PASS 未变" if before==after else "FAIL"))
# 半改行回查
half=cur.execute("""select count(*) from info_price where issue='2021-06' and (
    (city='全省' and ifnull(price_scope,'') not like 'PROVINCE%') or
    (city<>'全省' and ifnull(price_scope,'') like 'PROVINCE%'))""").fetchone()[0]
print("半改行（city 与 price_scope 不一致）：%d %s"%(half,"PASS" if half==0 else "FAIL"))
prov=cur.execute("select count(*) from info_price where issue='2021-06' and ifnull(price_scope,'') like 'PROVINCE%' and ifnull(usable,1)=1 and price>0").fetchone()[0]
print("省价桶现在（2021-06, usable=1, 有价）：%d 行"%prov)
print("-> %s"%p10)
