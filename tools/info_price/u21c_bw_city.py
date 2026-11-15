# -*- coding: utf-8 -*-
"""再补两组约束（同城 / 同城同级）看是否收敛到测试 110/100/161；同时导出翻面 70 行。"""
import csv, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"; DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
QTY=re.compile(r"^\s*\d+(?:\.\d+)?\s*(kg|t|m3|m2|m|㎡|m²|块|个|套)\s*(/\s*m2?|\s*/\s*㎡)?\s*$",re.I)
UW={"m3","m2","kg","t","m","个","套","块","根","台","组","副","片","条","支","对","座","樘","件","工日","元"}
def q(s):
    s=(s or "").strip()
    return bool(s) and (s.lower() in UW or bool(QTY.match(s)))
def un(u): return (u or "").strip().lower().replace("㎡","m2").replace("m²","m2")
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
byname=defaultdict(list)
for iid,nm,sp,u,pr,city,lvl in con.execute("select id,name,ifnull(spec,''),ifnull(unit,''),price,ifnull(city,''),ifnull(level,0) from info_price where issue='2021-06' and ifnull(usable,1)=1 and price>0"):
    byname[(nm or "").strip()].append((iid,sp,u,pr,city,lvl))
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"] in ("CITY","PROV") and str(r["keeps_R3"])=="1"]
def cls(prices):
    if not prices: return "无档"
    if len(prices)<=1: return "单档"
    lo,hi=min(prices),max(prices)
    return "≤20%" if (hi-lo)/lo<=0.20 else ">20%"
def run(label, pick):
    cnt=Counter(); flip=[]
    for r in rows:
        if (r["spec"] or "").strip(): continue
        nm=r["info_name"].strip(); cand=byname.get(nm,[])
        if not any((x[1] or "").strip() for x in cand): continue
        grp=pick(r,cand)
        ps=[x[3] for x in grp if (x[1] or "").strip() and not q(x[1])]
        k=cls(ps); cnt[k]+=1
        flip.append((r["project"],r["name"],nm,k,len(grp),len(ps)))
    print("%s 单档 %3d ｜ ≤20%% %3d ｜ >20%% %3d ｜ 合计 %3d"%(label,cnt["单档"],cnt["≤20%"],cnt[">20%"],sum(cnt.values())))
    return cnt,flip
def pick_cityu(r,cand):
    city=r.get("city",""); u=un(r["unit"])
    g=[x for x in cand if un(x[2])==u and (not city or x[4]==city)]
    return g or [x for x in cand if un(x[2])==u] or cand
def pick_city(r,cand):
    city=r.get("city","")
    g=[x for x in cand if not city or x[4]==city]
    return g or cand
def pick_lvl(r,cand):
    city=r.get("city","")
    g=[x for x in cand if (not city or x[4]==city)]
    lv={x[5] for x in g}
    if len(lv)==1: return g
    return [x for x in g if x[5]==max(lv)]
c5,f5=run("V5 同城+同单位+仅规格价", pick_cityu)
c6,f6=run("V6 同城+仅规格价      ", pick_city)
c7,f7=run("V7 同城+max(level)+仅规格价", pick_lvl)
out=os.path.join(G,"带宽口径_城市层级约束.csv")
with open(out,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f); w.writerow(["口径","工程","池材料","信息价名","判法","参与行数","有规格价行数"])
    for lb,fl in (("V5",f5),("V6",f6),("V7",f7)):
        for row in fl: w.writerow([lb]+list(row))
print("\n-> %s"%out)
print("\n目标对照：测试 单档110 / ≤20% 100 / >20% 161")
