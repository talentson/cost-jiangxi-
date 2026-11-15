# -*- coding: utf-8 -*-
"""省价 461 三版并列，基准集严格按 省价别名跨品目_清单.csv 的（池材料名,信息价名）精确配对取，
   并用清单「行数」列自校 105/24/24/2/2=157。再叠加引擎「同名多单位」名单剔 88。"""
import csv, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"
DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
MULTI=r"D:\dsh\计价软件\out\reports\同名多单位_剔除名单.csv"
FW={"×":"x","*":"x","X":"x","（":"(","）":")","－":"-","—":"-","–":"-"}
def norm(s):
    s=(s or "").strip()
    for a,b in FW.items(): s=s.replace(a,b)
    s=re.sub(r"\s+","",s); s=re.sub(r"-{2,}","-",s)
    return s.lower()
QTY=re.compile(r"^\s*\d+(?:\.\d+)?\s*(kg|t|m3|m2|m|块|个|套)\s*(/\s*m2)?\s*$",re.I)
UW={"m3","m2","kg","t","m","个","套","块","根","台","组","副","片","条","支","对","座","樘","件","工日","元"}
def nu(s): return (s or "").strip().lower().replace("㎡","m2").replace("m²","m2")
def isq(sp):
    s=nu(sp)
    return bool(s) and (s in UW or bool(QTY.match(s)))
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
byname=defaultdict(list); idname={}
for iid,nm,sp,u,pr in con.execute("select id,name,ifnull(spec,''),ifnull(unit,''),price from info_price where issue='2021-06' and ifnull(usable,1)=1 and price>0"):
    nm=(nm or "").strip(); byname[nm].append((iid,sp,u,pr)); idname[iid]=nm
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"]=="PROV" and str(r["keeps_R3"])=="1"]
alias_list=[(x["池材料名"].strip(), x["命中信息价名"].strip(), int(x["行数"])) for x in
            csv.DictReader(open(os.path.join(G,"省价别名跨品目_清单.csv"),encoding="utf-8-sig"))]
print("清单 5 对：", alias_list, " 合计 %d 行"%sum(a[2] for a in alias_list))
def dev(r):
    mp=float(r["market_price"]); ip=float(r["info_price"]); return (ip-mp)/mp if mp else None
def stats(v,label):
    s=sorted(v); n=len(s); med=s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2
    print("   %-28s n=%3d 中位=%+.4f within20=%5.2f%% over50=%5.2f%%"%(
        label,n,med,sum(1 for x in s if abs(x)<=0.20)/n*100, sum(1 for x in s if abs(x)>0.50)/n*100))
    return n,round(med,4)
alias_rows=[]; base=[]
pairs={(a,b) for a,b,_ in alias_list}
for r in rows:
    k=(r["name"].strip(), r["info_name"].strip())
    (alias_rows if k in pairs else base).append(r)
c=Counter((r["name"].strip(),r["info_name"].strip()) for r in alias_rows)
print("\n精确配对实得行数：")
for a,b,n in alias_list:
    print("   %-14s ← %-26s 清单 %3d ｜ 实得 %3d %s"%(a,b,n,c[(a,b)],"OK" if c[(a,b)]==n else "**不符**"))
print("   别名组合计 %d ｜ 基准集 %d"%(len(alias_rows),len(base)))
# 单位混用名单
multi=set()
if os.path.exists(MULTI):
    for x in csv.DictReader(open(MULTI,encoding="utf-8-sig")):
        for k in ("名称","材料名","name"):
            if x.get(k): multi.add(x[k].strip()); break
print("\n引擎同名多单位名单 %d 个名称"%len(multi))
base_nomulti=[r for r in base if r["name"].strip() not in multi and r["info_name"].strip() not in multi]
print("基准集按多单位名单再剔 %d 行 -> %d 行"%(len(base)-len(base_nomulti),len(base_nomulti)))
print("\n省价 461 三版并列：")
stats([dev(r) for r in rows], "① 全部 461")
stats([dev(r) for r in base], "② 剔 157 档位/品名")
stats([dev(r) for r in base_nomulti], "③ 再剔单位混用")
print("   461−%d−%d = %d"%(len(alias_rows),len(base)-len(base_nomulti),len(base_nomulti)))
