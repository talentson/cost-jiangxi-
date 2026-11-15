# -*- coding: utf-8 -*-
"""按「规格去重档数」判档：distinct spec<=1 -> 单档；否则按档价(最低/中位)算带宽。验证是否收敛 110/100/161。"""
import csv, os, re, sqlite3, sys, statistics
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"; DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
QTY=re.compile(r"^\s*\d+(?:\.\d+)?\s*(kg|t|m3|m2|m|㎡|m²|块|个|套)\s*(/\s*m2?|\s*/\s*㎡)?\s*$",re.I)
UW={"m3","m2","kg","t","m","个","套","块","根","台","组","副","片","条","支","对","座","樘","件","工日","元"}
def q(s):
    s=(s or "").strip(); return bool(s) and (s.lower() in UW or bool(QTY.match(s)))
def un(u): return (u or "").strip().lower().replace("㎡","m2").replace("m²","m2")
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
byname=defaultdict(list)
for iid,nm,sp,u,pr in con.execute("select id,name,ifnull(spec,''),ifnull(unit,''),price from info_price where issue='2021-06' and ifnull(usable,1)=1 and price>0"):
    byname[(nm or "").strip()].append((iid,sp,u,pr))
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"] in ("CITY","PROV") and str(r["keeps_R3"])=="1"]
def run(label, agg):
    cnt=Counter(); rec=[]
    for r in rows:
        if (r["spec"] or "").strip(): continue
        nm=r["info_name"].strip(); cand=byname.get(nm,[])
        u=un(r["unit"])
        grp=[x for x in cand if un(x[2])==u and (x[1] or "").strip() and not q(x[1])]
        tiers=defaultdict(list)
        for x in grp: tiers[x[1].strip()].append(x[3])
        if len(tiers)<=1: k="单档"
        else:
            pv=[agg(v) for v in tiers.values()]
            lo,hi=min(pv),max(pv); k="≤20%" if (hi-lo)/lo<=0.20 else ">20%"
        cnt[k]+=1; rec.append((r["project"],r["name"],nm,k,len(tiers)))
    print("%s 单档 %3d ｜ ≤20%% %3d ｜ >20%% %3d ｜ 合计 %3d"%(label,cnt["单档"],cnt["≤20%"],cnt[">20%"],sum(cnt.values())))
    return cnt,rec
c1,r1=run("D1 档价=各档最低价 ", min)
c2,r2=run("D2 档价=各档中位价 ", lambda v: statistics.median(v))
c3,r3=run("D3 档价=各档均价   ", lambda v: sum(v)/len(v))
out=os.path.join(G,"带宽口径_去重档.csv")
with open(out,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f); w.writerow(["口径","工程","池材料","信息价名","判法","规格档数"])
    for lb,rec in (("D1",r1),("D2",r2),("D3",r3)):
        for row in rec: w.writerow([lb]+list(row))
print("\n-> %s"%out)
print("目标：测试 单档110 / ≤20% 100 / >20% 161")
