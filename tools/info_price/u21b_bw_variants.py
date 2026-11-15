# -*- coding: utf-8 -*-
"""带宽口径对齐：同一批 371 行，按 4 种分组/取价口径各算一遍三分，看哪种收敛到 161/100/110。"""
import csv, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
G = r"D:\dsh\计价软件\out\信息价\_gate"
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
QTY = re.compile(r"^\s*\d+(?:\.\d+)?\s*(kg|t|m3|m2|m|㎡|m²|块|个|套)\s*(/\s*m2?|\s*/\s*㎡)?\s*$", re.I)
UW = {"m3","m2","kg","t","m","个","套","块","根","台","组","副","片","条","支","对","座","樘","件","工日","元"}
def q(s):
    s=(s or "").strip()
    if not s: return False
    return s.lower() in UW or bool(QTY.match(s))
def un(u): return (u or "").strip().lower().replace("㎡","m2").replace("m²","m2")
con = sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro", uri=True)
byname = defaultdict(list)
for iid,nm,sp,u,pr,city,lvl in con.execute("select id,name,ifnull(spec,''),ifnull(unit,''),price,ifnull(city,''),ifnull(level,0) from info_price where issue='2021-06' and ifnull(usable,1)=1 and price>0"):
    byname[(nm or "").strip()].append((iid,sp,u,pr,city,lvl))
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"] in ("CITY","PROV") and str(r["keeps_R3"])=="1"]
def classify(grp, mode):
    if mode=="all": prices=[x[3] for x in grp]
    else: prices=[x[3] for x in grp if (x[1] or "").strip() and not q(x[1])]
    if not prices: return "无档"
    if len(prices)<=1: return "单档"
    lo,hi=min(prices),max(prices)
    return "≤20%" if (hi-lo)/lo<=0.20 else ">20%"
variants={
 "V1 同单位+仅规格价": lambda nm,pu,cand: ([x for x in cand if un(x[2])==pu] or cand, "spec"),
 "V2 全单位+仅规格价": lambda nm,pu,cand: (cand,"spec"),
 "V3 同单位+全部价   ": lambda nm,pu,cand: ([x for x in cand if un(x[2])==pu] or cand,"all"),
 "V4 全单位+全部价   ": lambda nm,pu,cand: (cand,"all"),
}
res={}
for name,fn in variants.items():
    cnt=Counter(); per=[]
    for r in rows:
        ps=(r["spec"] or "").strip()
        if ps: continue                      # 只看池无档
        nm=r["info_name"].strip(); cand=byname.get(nm,[])
        if not any((x[1] or "").strip() for x in cand): continue   # 只看信息有档
        grp,mode=fn(nm,un(r["unit"]),cand)
        k=classify(grp,mode); cnt[k]+=1
        per.append((r["project"],r["name"],nm,k,len(grp)))
    res[name]=(cnt,per)
    print("%s  单档 %3d ｜ ≤20%% %3d ｜ >20%% %3d ｜ 合计 %3d" % (name,cnt["单档"],cnt["≤20%"],cnt[">20%"],sum(cnt.values())))
# 明细落盘（V1 与我 v3 一致，V4 是测试最可能的口径）
import json
out=os.path.join(G,"带宽口径_四变体对照.csv")
with open(out,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f); w.writerow(["口径","工程","池材料","信息价名","判法","参与行数"])
    for name,(cnt,per) in res.items():
        for row in per: w.writerow([name]+list(row))
print("\n-> %s"%out)
# 目标 161/100/110 反查：谁 >20% 且 带宽刚好卡在 20% 附近
print("\n目标对照：测试 单档110 / ≤20% 100 / >20% 161")
