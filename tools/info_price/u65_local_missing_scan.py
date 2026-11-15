# -*- coding: utf-8 -*-
"""按生石灰那一类扫：13 本用到的材料里，景德镇 0 行、但省价有行的是哪些
   输出：材料 / 13本行数 / 景德镇行数 / 省价行数 / 省价价格 / 备注"""
import json, os, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
books=json.load(open(os.path.join(B,r"out\reports\表05_全量.json"),encoding="utf-8"))
use=defaultdict(set)
for bk in books:
    pj=str(bk.get("工程") or "")
    for x in (bk.get("行") or []):
        nm=str(x.get("name") or "").strip()
        if nm: use[nm].add(pj)
print("13 本涉及材料 %d 个名称"%len(use))
con=sqlite3.connect("file:"+os.path.join(B,r"out\信息价\info_price.sqlite").replace("\\","/")+"?mode=ro",uri=True)
rows=[]
for nm,projs in use.items():
    jd=con.execute("""select count(*),min(price),max(price) from info_price where issue='2021-06'
        and name=? and city='景德镇' and ifnull(usable,1)=1 and price>0""",(nm,)).fetchone()
    pv=con.execute("""select count(*),min(price),max(price) from info_price where issue='2021-06'
        and name=? and ifnull(price_scope,'') like 'PROVINCE%' and ifnull(usable,1)=1 and price>0""",(nm,)).fetchone()
    if jd[0]==0 and pv[0]>0:
        rows.append((nm,len(projs),jd[0],pv[0],pv[1],pv[2]))
rows.sort(key=lambda x:(-x[1],-x[3]))
print("\n「本市 0 行 · 省价有行」的材料：%d 个"%len(rows))
for nm,npj,njd,npv,pmin,pmax in rows:
    print("   %-24s 13本中出现 %2d 本 ｜ 省价 %d 行 %s%s"%(
        nm[:24],npj,npv,round(pmin,2),"" if pmin==pmax else "～%s"%round(pmax,2)))
print("\n「本市 0 行 · 省价也没有」的材料：")
none=[]
for nm,projs in use.items():
    jd=con.execute("select count(*) from info_price where issue='2021-06' and name=? and city='景德镇' and ifnull(usable,1)=1 and price>0",(nm,)).fetchone()[0]
    pv=con.execute("select count(*) from info_price where issue='2021-06' and name=? and ifnull(price_scope,'') like 'PROVINCE%' and ifnull(usable,1)=1 and price>0",(nm,)).fetchone()[0]
    if jd==0 and pv==0: none.append((nm,len(projs)))
print("   %d 个"%(len(none)),[n for n,_ in sorted(none,key=lambda x:-x[1])[:12]])
