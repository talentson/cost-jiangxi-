# -*- coding: utf-8 -*-
"""CITY 剔 SMA-13/SMA-13C（牌号不符）后的 within20/over50 + 表-05 全量件结构探查。"""
import csv, os, sys, json
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"]=="CITY" and str(r["keeps_R3"])=="1"]
def dev(r):
    mp=float(r["market_price"]); ip=float(r["info_price"]); return (ip-mp)/mp if mp else None
def stats(v,label):
    s=sorted(v); n=len(s); med=s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2
    r_=dict(n=n,median=round(med,4),within20=round(sum(1 for x in s if abs(x)<=0.20)/n,4),
            over50=round(sum(1 for x in s if abs(x)>0.50)/n,4))
    print("   %-22s n=%3d 中位=%+.4f within20=%6.2f%% over50=%6.2f%%"%(label,r_["n"],r_["median"],r_["within20"]*100,r_["over50"]*100))
    return r_
sma=[r for r in rows if r["spec"].strip().upper().startswith("SMA")]
print("CITY 359；SMA 牌号不符 %d 行"%len(sma))
for r in sma: print("   %s 池档=%r -> 信息名=%r 预算=%s 信息=%s 偏差=%+.2f%%"%(r["name"],r["spec"],r["info_name"],r["market_price"],r["info_price"],(dev(r) or 0)*100))
base=[r for r in rows if r not in sma]
a=stats([dev(r) for r in rows],"剔除前 359")
b=stats([dev(r) for r in base],"剔除后 %d"%len(base))
print("   占比 2,362 分母：%.2f%% -> %.2f%%"%(len(rows)/2362*100,len(base)/2362*100))
print("\n== 表-05 全量件结构 ==")
p=r"D:\dsh\计价软件\out\reports\表05_全量.json"
d=json.load(open(p,encoding="utf-8"))
print("  顶层类型 %s"%type(d).__name__)
if isinstance(d,dict):
    print("  键：",list(d.keys())[:15])
    for k,v in list(d.items())[:3]:
        print("   %s -> %s"%(k, (str(v)[:220])))
elif isinstance(d,list):
    print("  条数 %d"%len(d)); print("  首条键：",list(d[0].keys()) if isinstance(d[0],dict) else d[0])
    print("  样例：",json.dumps(d[0],ensure_ascii=False)[:400])
