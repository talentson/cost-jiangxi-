# -*- coding: utf-8 -*-
"""v3 增列「分市待核实行数」：城市为「分市·待核实」的行单列，不混进 WARN。
   同时输出：哪些页既有横版多市、又有分市待核实（这类要单独看）"""
import csv, os, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"; G=os.path.join(B,r"out\信息价\_gate")
DB=os.path.join(B,r"out\信息价\info_price.sqlite")
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
pend={}
for pg,c in con.execute("""select page,count(*) from info_price where issue='2021-06'
        and city='分市·待核实' group by page"""):
    pend[str(pg)]=c
rows=list(csv.DictReader(open(os.path.join(G,"L3L4_列名城市映射_v3.csv"),encoding="utf-8-sig")))
tot=0
for r in rows:
    n=pend.get(r["页"],0); r["分市待核实行数"]=n; tot+=n
print("分市·待核实 合计 %d 行，涉及 %d 页：%s"%(tot,len(pend),sorted(pend.items(), key=lambda x:-x[1])))
print("\n这些页的版式：")
for r in rows:
    if r["分市待核实行数"]:
        print("   p%-4s 版式=%-10s 判定=%-14s 行%-4s 其中待核实%s"%(r["页"],r["页版式"],r["判定v3"],r["行数"],r["分市待核实行数"]))
p=os.path.join(G,"L3L4_列名城市映射_v4.csv")
with open(p,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print("\n-> %s"%p)
print("版式分布：",dict(Counter(r["页版式"] for r in rows)))
print("可做同城校验的页（竖版单市/L5）：%d 页"%sum(1 for r in rows if r["页版式"]=="竖版单市" or r["判定v3"].startswith("L5")))
