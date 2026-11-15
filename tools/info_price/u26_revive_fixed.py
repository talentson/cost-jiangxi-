# -*- coding: utf-8 -*-
"""⊂ 恢复终版：三处修正
  ① QTY 正则先归一 m²/㎡/M2 -> m2（上一版 0.2kg/m² 未识别，底漆被误判单档）
  ② spec 空/用量形态 = 不可比，判「命中」而非「不恢复」（Chief：空 spec 不算档 = 无从比较）
  ③ 别名组按池材料名 startswith 匹配（半硬塑料管 φ32 这类带规格后缀的）
  判定三态：挡（多档 bw>20%）/ 命中（单档 或 无档）/ COLUMN_SHIFT（用量形态，先修列再判）
"""
import csv, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"; DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
UW={"m3","m2","kg","t","m","个","套","块","根","台","组","副","片","条","支","对","座","樘","件","工日","元"}
QTY=re.compile(r"^\s*\d+(?:\.\d+)?\s*(kg|t|m3|m2|m|块|个|套)\s*(/\s*m2)?\s*$",re.I)
def normu(s):
    return (s or "").strip().lower().replace("㎡","m2").replace("m²","m2").replace("立方米","m3")
def isq(sp):
    s=normu(sp)
    if not s: return False
    return s in UW or bool(QTY.match(s))
def un(u): return normu(u)
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
byname=defaultdict(list); idname={}
for iid,nm,sp,u,pr in con.execute("select id,name,ifnull(spec,''),ifnull(unit,''),price from info_price where issue='2021-06' and ifnull(usable,1)=1 and price>0"):
    nm=(nm or "").strip(); byname[nm].append((iid,sp,u,pr)); idname[iid]=nm
PAIRS=[("石质立缘石","路缘石"),("底漆","基层加固封闭底漆PR118"),("脱模剂","高效脱模剂"),
       ("半硬塑料管","加筋塑料管"),("电缆桥架","槽式喷塑电缆桥架")]
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"]=="PROV" and str(r["keeps_R3"])=="1"]
def dev(r):
    mp=float(r["market_price"]); ip=float(r["info_price"]); return (ip-mp)/mp if mp else None
def stats(v):
    s=sorted(v); n=len(s); med=s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2
    return dict(n=n,median=round(med,4),within20=round(sum(1 for x in s if abs(x)<=0.20)/n,4),
                over50=round(sum(1 for x in s if abs(x)>0.50)/n,4))
def id_of(r):
    s=(r["info_id"] or "").strip()
    return int(s) if s.isdigit() else None
def judge(r):
    iid=id_of(r); nm=idname.get(iid) if iid else None
    if not nm: return ("无定位",0,None,None,None,"")
    cand=byname[nm]; pu=un(r["unit"]); same=[x for x in cand if un(x[2])==pu] or cand
    st=defaultdict(list); nq=0
    for x in same:
        sp=(x[1] or "").strip()
        if not sp: continue
        if isq(sp): nq+=1
        else: st[sp].append(x[3])
    if nq and not st: return ("COLUMN_SHIFT·用量形态",0,None,None,None,"spec=%s 属用量形态"%[x[1] for x in same if (x[1] or "").strip()][:1])
    if not st: return ("命中·无档不可比",0,None,None,None,"spec 全空")
    pv=[min(v) for v in st.values()]; lo,hi=min(pv),max(pv); bw=(hi-lo)/lo if lo else 9
    if len(st)==1: return ("命中·单档",1,lo,hi,0.0,"")
    return (("挡·带宽>20%" if bw>0.20 else "命中·带宽≤20%"),len(st),lo,hi,round(bw,4),"")
alias=[]; base=[]
for r in rows:
    nm=idname.get(id_of(r)) or ""
    hit=None
    for a,b in PAIRS:
        if nm and (b in nm or r["name"].strip().startswith(a) and b[:2] in nm): hit=(a,b); break
    (alias if hit else base).append((r,hit))
print("PROV 461：别名组 %d ｜其余 %d"%(len(alias),len(base)))
print("按对：",dict(Counter("%s←%s"%h for _,h in alias)))
vs=Counter(); revive=[]
for r,h in alias:
    v,n,lo,hi,bw,note=judge(r)
    vs[("%s←%s"%h,v)]+=1
    if v.startswith("命中") or v.startswith("COLUMN_SHIFT"): revive.append((r,v))
print("\n逐对判定：")
for (k,v),c in sorted(vs.items(),key=lambda x:-x[1]):
    print("   %-42s %-22s %d 行"%(k,v,c))
keepA=[r for r,v in revive]
cur=stats([dev(r) for r,_ in base]); new=stats([dev(r) for r,_ in base]+[dev(r) for r in keepA])
print("\n省价三档（基准 304 = 461−157，157 按别名组现算 %d）："%len(alias))
print("  现行 n=%d median=%+.4f within20=%.2f%% over50=%.2f%%"%(cur["n"],cur["median"],cur["within20"]*100,cur["over50"]*100))
print("  恢复 +%d 行 n=%d median=%+.4f within20=%.2f%% over50=%.2f%%"%(len(keepA),new["n"],new["median"],new["within20"]*100,new["over50"]*100))
print("  其中 COLUMN_SHIFT 待修列 %d 行"%sum(1 for _,v in revive if v.startswith("COLUMN")))
out=os.path.join(G,"subset恢复_终版.csv")
with open(out,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f); w.writerow(["池材料","信息价名(回库)","工程","单位","预算价","信息价","偏差","档数","带宽","判定","备注"])
    for r,h in alias:
        v,n,lo,hi,bw,note=judge(r); d=dev(r)
        w.writerow([r["name"],idname.get(id_of(r),""),r["project"],r["unit"],r["market_price"],r["info_price"],
                    round(d,4) if d is not None else "", n, bw, v, note])
print("\n-> %s（%d 行）"%(out,len(alias)))
