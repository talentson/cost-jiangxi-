# -*- coding: utf-8 -*-
"""9 个「本市 0 行·省价有行」材料按两条判据重判：
   (a) 省价行与项目 同单位 ∧ 同档？ (b) 价差 ≤3 倍？
   两条都过 -> 可算·落 PROVINCE 桶；并算石屑进桶后的金额变化（预登记）"""
import json, os, re, sqlite3, sys
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
con=sqlite3.connect("file:"+os.path.join(B,r"out\信息价\info_price.sqlite").replace("\\","/")+"?mode=ro",uri=True)
books=json.load(open(os.path.join(B,r"out\reports\表05_全量.json"),encoding="utf-8"))
# 13 本里的材料行
proj=defaultdict(list)
for bk in books:
    pj=str(bk.get("工程") or "")
    for x in (bk.get("行") or []):
        proj[str(x.get("name") or "").strip()].append((pj,x))
NINE=["乳化沥青","粉煤灰","生石灰","抗裂贴","石屑","棉纱头","清油","氧气","草袋"]
def nu(u): return (u or "").strip().lower().replace("㎡","m2").replace("m²","m2").replace("m3","m3").replace("m³","m3")
print("%-10s %-6s %-6s %-8s %-10s %-8s %s"%("材料","项目单位","省价单位","同单位","价差(倍)","结论","说明"))
detail=[]
for nm in NINE:
    if nm not in proj: continue
    ps=[x for _,x in proj[nm]]
    us={nu(x.get("unit")) for x in ps}
    prs=[float(x.get("market_price")) for x in ps if x.get("market_price") not in (None,"")]
    sp=con.execute("""select id,page,unit,price,ifnull(spec,'') from info_price where issue='2021-06' and name=?
        and ifnull(price_scope,'') like 'PROVINCE%' and ifnull(usable,1)=1 and price>0""",(nm,)).fetchall()
    if not sp: print("%-10s 无省价可用行"%nm); continue
    sid,spg,sunit,sprice,sspec=sp[0]
    same_unit = nu(sunit) in us
    mp=min(prs) if prs else None
    ratio=(sprice/mp) if mp else None
    okA = same_unit
    okB = ratio is not None and ratio<=3.0
    if okA and okB: concl="可算·进PROVINCE"
    elif not okA: concl="单位不符"
    else: concl="价差超限"
    note="省价 id=%s p%s %s %s%s"%(sid,spg,sunit,sprice,(" spec=%r"%sspec) if sspec else "")
    if ratio: note+=" ｜ 项目预算最低 %s → %.2f 倍"%(mp,ratio)
    print("%-10s %-8s %-8s %-6s %-8s %-14s %s"%(nm[:10],"/".join(sorted(us))[:8],nu(sunit),("是" if okA else "否"),
          ("%.2f"%(ratio or 0)),concl,note))
    detail.append((nm,concl,ratio,sprice,mp,sid,spg))
# 石屑进 PROVINCE 桶的金额预登记
print("\n== 石屑进 PROVINCE 桶的金额预登记 ==")
rows=proj.get("石屑",[])
by=defaultdict(float)
for pj,x in rows:
    try:
        qty=float(x.get("qty") or 0); mk=float(x.get("market_price") or 0)
    except: continue
    info=142.0/1.13   # 表-05 除税口径
    by[pj]+= (info-mk)*qty
for pj,v in by.items(): print("   %-14s Δ = %+.2f"%(pj,v))
print("   合计 Δ = %+.2f"%sum(by.values()))
