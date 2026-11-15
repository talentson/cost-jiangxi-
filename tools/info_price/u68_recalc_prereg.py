# -*- coding: utf-8 -*-
"""① 先用表-05 现有行反推价差公式（四个数：info/budget/market/diff）
   ② 按反推结果重算石屑、乳化沥青逐本 Δ；税率读行内 tax"""
import json, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
books=json.load(open(os.path.join(B,r"out\reports\表05_全量.json"),encoding="utf-8"))
con=sqlite3.connect("file:"+os.path.join(B,r"out\信息价\info_price.sqlite").replace("\\","/")+"?mode=ro",uri=True)
print("== ① 反推公式（拿现有可算行自身的四个数）==")
for bk in books[:2]:
    pj=str(bk.get("工程"))
    for x in (bk.get("行") or []):
        if x.get("status") and "可算" in str(x.get("status")):
            info=float(x.get("info_price")); bud=float(x.get("budget_price"))
            mkt=x.get("market_price"); dp=x.get("diff_price")
            print("   %-12s %-16s info=%s budget=%s market=%s diff=%s ｜ info−budget=%+.2f  info−market=%+.2f"%(
                pj[:12],str(x.get("name"))[:16],info,bud,mkt,dp,info-bud,
                (info-float(mkt)) if mkt not in (None,"") else float('nan')))
    if pj.startswith("白改黑-兴园"): break
print("\n== ② 按 (price/(1+tax) − budget_price) × qty 重算 ==")
for nm in ("石屑","乳化沥青"):
    sp=con.execute("""select id,page,price,ifnull(tax,'') from info_price where issue='2021-06' and name=?
        and ifnull(price_scope,'') like 'PROVINCE%' and ifnull(usable,1)=1 and price>0""",(nm,)).fetchall()
    if not sp: print("%s 无省价行"%nm); continue
    sid,spg,price,tax=sp[0]
    rate=float(tax.strip('%'))/100 if tax.strip('%').replace('.','').isdigit() else 0.13
    duty=price/(1+rate)
    print("\n%s：id=%s p%s price=%s tax=%s → 除税 %.4f"%(nm,sid,spg,price,tax,duty))
    tot=0.0; lines=[]
    for bk in books:
        pj=str(bk.get("工程") or "")
        for x in (bk.get("行") or []):
            if str(x.get("name") or "").strip()!=nm: continue
            qty=x.get("qty"); 
            if qty in (None,""): continue
            q=float(qty); bud=float(x.get("budget_price"))
            d=(duty-bud)*q; tot+=d
            lines.append((pj,q,bud,d))
    for pj,q,bud,d in lines:
        print("   %-14s qty %10.4f 定额价 %7.2f 单价差 %8.4f Δ %+12.2f"%(pj[:14],q,bud,duty-bud,d))
    print("   %s 合计 Δ %+.2f"%(nm,tot))
