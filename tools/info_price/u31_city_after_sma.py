# -*- coding: utf-8 -*-
"""① CITY 剔 12 行 SMA（牌号不符）后的 within20 / over50；② 定位表-05 JSON 供跨系统断言。"""
import csv, os, sys, glob, json
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"]=="CITY" and str(r["keeps_R3"])=="1"]
def dev(r):
    mp=float(r["market_price"]); ip=float(r["info_price"]); return (ip-mp)/mp if mp else None
def stats(v,label):
    s=sorted(v); n=len(s); med=s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2
    print("   %-30s n=%3d 中位=%+.4f within20=%6.2f%% over50=%6.2f%%"%(
        label,n,med,sum(1 for x in s if abs(x)<=0.20)/n*100,sum(1 for x in s if abs(x)>0.50)/n*100))
    return dict(n=n,median=round(med,4),within20=round(sum(1 for x in s if abs(x)<=0.20)/n,4),
                over50=round(sum(1 for x in s if abs(x)>0.50)/n,4))
sma=[r for r in rows if r["name"].strip()=="细粒式沥青混凝土" and "AC" in r["info_name"]+r["spec"]]
print("CITY 命中 %d 行；待剔 SMA 行 %d"%(len(rows),len(sma)))
base=[r for r in rows if r not in sma]
a=stats([dev(r) for r in rows],"剔除前 359")
b=stats([dev(r) for r in base],"剔除后 %d"%len(base))
print("   分母 2,362：359/2362=%.2f%%  ->  %d/2362=%.2f%%"%(len(rows)/2362*100,len(base),len(base)/2362*100))
print("\n那 12 行逐行：")
for r in sma[:12]:
    d=dev(r); print("   %-10s 池=%r 信息=%r 预算=%s 信息价=%s 偏差=%+.2f%%"%(
        r["name"], r["spec"], r["info_name"], r["market_price"], r["info_price"], (d or 0)*100))
print("\n== 表-05 JSON 定位 ==")
cands=[]
for pat in (r"out\reports\**\*.json", r"out\real\**\*.json", r"out\**\t05*.json", r"out\**\*T05*.json"):
    cands+=glob.glob(pat, recursive=True)
cands=sorted(set(cands), key=lambda p:-os.path.getmtime(p))
for p in cands[:12]:
    print("   %s  %d B"%(p, os.path.getsize(p)))
