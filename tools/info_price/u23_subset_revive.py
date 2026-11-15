# -*- coding: utf-8 -*-
"""⊂ 恢复（Chief 裁定：⊂ ∧ (单档 ∨ 带宽≤20%)，用量形态不恢复）+ 省价覆盖率新旧并列。"""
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
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"] in ("CITY","PROV") and str(r["keeps_R3"])=="1"]
prov=[r for r in rows if r["hit_scope"]=="PROV"]
def dev(r):
    mp=float(r["market_price"]); ip=float(r["info_price"]); return (ip-mp)/mp if mp else None
def stats(v):
    if not v: return dict(n=0)
    s=sorted(v); n=len(s)
    med=s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2
    return dict(n=n, median=round(med,4), within20=round(sum(1 for x in s if abs(x)<=0.20)/n,4),
                over50=round(sum(1 for x in s if abs(x)>0.50)/n,4))
# 已剔除的 157（别名集）：用 info_name→池名 反查不现实，改用「池名⊂info名 或 info名⊂池名」近似标出
sub_rows=[]
for r in prov:
    a=r["name"].strip(); b=r["info_name"].strip()
    if a and b and a!=b and a in b:
        nm=b; u=un(r["unit"]); cand=byname.get(nm,[])
        same=[x for x in cand if un(x[2])==u] or cand
        spec_tiers=defaultdict(list); n_qty=0
        for x in same:
            if (x[1] or "").strip():
                if isq(x[1]): n_qty+=1
                else: spec_tiers[x[1].strip()].append(x[3])
        if not spec_tiers:
            verdict="用量形态/全空·不恢复(COLUMN_SHIFT)"
        elif len(spec_tiers)==1:
            verdict="单档·恢复"
        else:
            pv=[min(v) for v in spec_tiers.values()]
            bw=(max(pv)-min(pv))/min(pv)
            verdict="带宽≤20%·恢复" if bw<=0.20 else "带宽>20%·不恢复"
        sub_rows.append((r,verdict))
print("PROV 命中 %d 行；⊂ 候选 %d 行"%(len(prov),len(sub_rows)))
print("  ⊂ 判定分布：",dict(Counter(v for _,v in sub_rows)))
revive=[r for r,v in sub_rows if v.endswith("恢复")]
print("  恢复 %d 行"%len(revive))
cur=stats([dev(r) for r in prov if dev(r) is not None])
new=stats([dev(r) for r in prov if dev(r) is not None and (r in revive or r not in [x for x,_ in sub_rows])])
print("\n省价 461 三档：")
print("  现行（157 剔除）      n=%d median=%.4f within20=%.2f%% over50=%.2f%%"%(cur["n"],cur["median"],cur["within20"]*100,cur["over50"]*100))
print("  ⊂ 恢复后            n=%d median=%.4f within20=%.2f%% over50=%.2f%%"%(new["n"],new["median"],new["within20"]*100,new["over50"]*100))
out=os.path.join(G,"subset恢复_逐行.csv")
with open(out,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f); w.writerow(["工程","池材料","信息价名","单位","预算价","信息价","偏差","判定"])
    for r,v in sub_rows:
        d=dev(r); w.writerow([r["project"],r["name"],r["info_name"],r["unit"],r["market_price"],r["info_price"],round(d,4) if d is not None else "",v])
print("\n-> %s（%d 行）"%(out,len(sub_rows)))
