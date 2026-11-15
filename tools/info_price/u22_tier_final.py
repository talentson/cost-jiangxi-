# -*- coding: utf-8 -*-
"""档位校验终版（口径对齐测试：按「规格去重档数」判档，不再按行数）
  顺序：COLUMN_SHIFT(信息价侧 spec 用量形态) -> 同单位 -> 空 spec 不算档 -> 档数/带宽 -> 命中
  ⊂ 恢复条件（Chief 裁定）：⊂ ∧ (单档 ∨ 带宽≤20%)，用量形态不恢复
"""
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
for iid,nm,sp,u,pr,city in con.execute("select id,name,ifnull(spec,''),ifnull(unit,''),price,ifnull(city,'') from info_price where issue='2021-06' and ifnull(usable,1)=1 and price>0"):
    byname[(nm or "").strip()].append((iid,sp,u,pr,city))
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"] in ("CITY","PROV") and str(r["keeps_R3"])=="1"]
def tier_of(r):
    """返回 (判法, 档数, 最低, 最高, 带宽, 说明)"""
    nm=r["info_name"].strip(); u=un(r["unit"]); cand=byname.get(nm,[])
    if not cand: return ("信息价无此名",0,None,None,None,"")
    qty=[x for x in cand if isq(x[1])]
    real=[x for x in cand if (x[1] or "").strip() and not isq(x[1])]
    same=[x for x in cand if un(x[2])==u]
    if len({un(x[2]) for x in cand})>=2 and not same:
        return ("同名多单位·不判档",0,None,None,None,"命中的单位在本名他档中不存在（%s）"%",".join(sorted({x[2] for x in cand})[:4]))
    base=same if same else cand
    tiers=defaultdict(list)
    for x in base:
        if (x[1] or "").strip() and not isq(x[1]): tiers[x[1].strip()].append(x[3])
    if not tiers:
        note="spec 全空或用量形态(%d 行)"%len(qty) if qty else "spec 全空"
        return ("信息无档·不参与带宽",0,None,None,None,note)
    if len(tiers)==1:
        return ("单档·必须命中",1,min(sum(tiers.values(),[])),max(sum(tiers.values(),[])),0.0,"")
    pv=[min(v) for v in tiers.values()]
    lo,hi=min(pv),max(pv); bw=(hi-lo)/lo if lo else 9
    k="多档·带宽≤20%·取中位" if bw<=0.20 else "多档·带宽>20%·判不可比"
    return (k,len(tiers),lo,hi,round(bw,4),",".join(sorted(tiers)[:5]))
detail=[]; cnt=Counter()
for r in rows:
    if (r["spec"] or "").strip():            # 池有档，不在带宽口径内
        continue
    k,n,lo,hi,bw,note=tier_of(r)
    cnt[k]+=1
    detail.append(dict(工程=r["project"],池材料=r["name"],池规格="",单位=r["unit"],
                       信息价名=r["info_name"],info_id=r["info_id"],档数=n,
                       最低=lo,最高=hi,带宽=bw,判法=k,说明=note))
print("池无档命中行 %d："%len(detail))
for k,v in cnt.most_common(): print("   %-26s %d"%(k,v))
blocked=cnt.get("多档·带宽>20%·判不可比",0)
asrts=[("① 挡掉 ≤161",blocked<=161,blocked),
       ("② 池无档∧信息无档 ==301",cnt.get("信息无档·不参与带宽",-1)==301,cnt.get("信息无档·不参与带宽",-1)),
       ("③ 有档行不得为 0 且单档==110",cnt.get("单档·必须命中",-1)==110,cnt.get("单档·必须命中",-1))]
print("\n== 断言 ==")
for n,ok,v in asrts: print("   %s %-30s 实测=%s"%("PASS" if ok else "FAIL",n,v))
p=os.path.join(G,"档位校验终版_逐行带宽.csv")
with open(p,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(detail[0].keys())); w.writeheader(); w.writerows(detail)
print("\n-> %s（%d 行）"%(p,len(detail)))
