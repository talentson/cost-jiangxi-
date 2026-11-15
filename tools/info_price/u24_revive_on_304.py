# -*- coding: utf-8 -*-
"""以「157 剔除后 304 行」为基准，算 ⊂ 恢复（单档 ∨ 带宽≤20%，用量形态不恢复）。
   5 对 157 行清单写死，避免再用近似判据。"""
import csv, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"; DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
QTY=re.compile(r"^\s*\d+(?:\.\d+)?\s*(kg|t|m3|m2|m|㎡|m²|块|个|套)\s*(/\s*m2?|\s*/\s*㎡)?\s*$",re.I)
UW={"m3","m2","kg","t","m","个","套","块","根","台","组","副","片","条","支","对","座","樘","件","工日","元"}
def isq(s):
    s=(s or "").strip(); return bool(s) and (s.lower() in UW or bool(QTY.match(s)))
def un(u): return (u or "").strip().lower().replace("㎡","m2").replace("m²","m2")
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
byname=defaultdict(list)
for iid,nm,sp,u,pr in con.execute("select id,name,ifnull(spec,''),ifnull(unit,''),price from info_price where issue='2021-06' and ifnull(usable,1)=1 and price>0"):
    byname[(nm or "").strip()].append((iid,sp,u,pr))
PAIRS=[("石质立缘石","路缘石"),("底漆","基层加固封闭底漆PR118"),("脱模剂","高效脱模剂"),
       ("半硬塑料管","加筋塑料管"),("电缆桥架","槽式喷塑电缆桥架")]
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"]=="PROV" and str(r["keeps_R3"])=="1"]
def dev(r):
    mp=float(r["market_price"]); ip=float(r["info_price"]); return (ip-mp)/mp if mp else None
def stats(v):
    s=sorted(v); n=len(s)
    med=s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2
    return dict(n=n,median=round(med,4),within20=round(sum(1 for x in s if abs(x)<=0.20)/n,4),
                over50=round(sum(1 for x in s if abs(x)>0.50)/n,4))
def name_of_pair(r):
    for a,b in PAIRS:
        # info_name 可能带规格后缀
        if b in r["info_name"]: return (a,b)
    return None
alias=[]; base=[]
for r in rows:
    pr = name_of_pair(r)
    if pr: alias.append((r,pr))
    else: base.append(r)
print("PROV 461 = 别名组 %d + 其余 %d"%(len(alias),len(base)))
def tier(r):
    """返回 (档数, 最低, 最高, 带宽, 说明)"""
    nm=r["info_name"].strip(); u=un(r["unit"])
    cand=byname.get(nm,[]) or [x for k,v in byname.items() if nm in k for x in v]
    same=[x for x in cand if un(x[2])==u] or cand
    st=defaultdict(list); nq=0
    for x in same:
        if (x[1] or "").strip():
            if isq(x[1]): nq+=1
            else: st[x[1].strip()].append(x[3])
    if not st: return (0,None,None,None,"用量形态 %d 行/全空"%nq)
    pv=[min(v) for v in st.values()]
    lo,hi=min(pv),max(pv); bw=(hi-lo)/lo if lo else 9
    return (len(st),lo,hi,round(bw,4),"")
revive=[]; verdicts=Counter()
for r,pr in alias:
    n,lo,hi,bw,note=tier(r)
    if n==0: v="不恢复·COLUMN_SHIFT/无档（%s）"%note
    elif n==1: v="恢复·单档"
    elif bw is not None and bw<=0.20: v="恢复·带宽≤20%"
    else: v="不恢复·带宽>20%%"
    verdicts[(pr[0]+"←"+pr[1], v)]+=1
    if v.startswith("恢复"): revive.append(r)
print("\n5 对逐对判定：")
for (k,v),c in sorted(verdicts.items()):
    print("   %-34s %-22s %d 行"%(k,v,c))
cur=stats([dev(r) for r in base])
new=stats([dev(r) for r in base+revive])
print("\n省价三档（基准 = 157 剔除后）：")
print("  现行 304 行     n=%d median=%+.4f within20=%.2f%% over50=%.2f%%"%(cur["n"],cur["median"],cur["within20"]*100,cur["over50"]*100))
print("  ⊂ 恢复 +%d 行   n=%d median=%+.4f within20=%.2f%% over50=%.2f%%"%(len(revive),new["n"],new["median"],new["within20"]*100,new["over50"]*100))
out=os.path.join(G,"subset恢复_基于304.csv")
with open(out,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f); w.writerow(["池材料","信息价名","工程","单位","预算价","信息价","偏差","判定"])
    for r,pr in alias:
        n,lo,hi,bw,note=tier(r); d=dev(r)
        v = "不恢复" if n==0 else ("恢复" if (n==1 or (bw is not None and bw<=0.20)) else "不恢复")
        w.writerow([r["name"],r["info_name"],r["project"],r["unit"],r["market_price"],r["info_price"],
                    round(d,4) if d is not None else "", "%s 档数=%d 带宽=%s"%(v,n,bw)])
print("\n-> %s（%d 行）"%(out,len(alias)))
