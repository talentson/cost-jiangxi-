# -*- coding: utf-8 -*-
"""闸用基期价(budget_price)、金额用预算价(market_price) —— 复核 5 个进桶材料
   石屑逐本：基期价 → 倍数 → 是否过闸 → Δ"""
import json, os, sys
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
books=json.load(open(os.path.join(B,r"out\reports\表05_全量.json"),encoding="utf-8"))
IN=[("石屑",142.0/1.13),("棉纱头",4.05/1.13),("氧气",3.61/1.13),("清油",11.5/1.13),("乳化沥青",3.6/1.13)]
print("== 闸：基期价倍数（省价除税 / 基期价），≤3 才过 ==")
for nm,info_duty in IN:
    print("\n%s（省价除税 %.4f）"%(nm,info_duty))
    tot=0.0; det=[]
    for bk in books:
        pj=str(bk.get("工程") or "")
        for x in (bk.get("行") or []):
            if str(x.get("name") or "").strip()!=nm: continue
            try:
                bp=float(x.get("budget_price")); mp=float(x.get("market_price")); qty=x.get("qty")
                qty=float(qty) if qty not in (None,"") else 0.0
            except: continue
            ratio=info_duty/bp if bp else None
            passed = ratio is not None and ratio<=3.0
            d=(info_duty-mp)*qty if passed else 0.0
            tot+=d; det.append((pj,bp,mp,qty,ratio,passed,d))
    for pj,bp,mp,qty,r,p_,d in det:
        print("   %-14s 基期 %7.2f 预算 %7.2f qty %10.4f 倍数 %5.2f %s Δ %+10.2f"%(
            pj[:14],bp,mp,qty,r or 0,"过闸" if p_ else "**拦**",d))
    print("   %s 合计 Δ %+.2f（省价除税 %.4f）"%(nm,tot,info_duty))
