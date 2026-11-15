# -*- coding: utf-8 -*-
"""跨系统断言终版：按 (工程, 材料) 逐本比，不看名称聚合。
   红：覆盖率判命中 ∧ 表-05 该本该材料状态为「与匹配相关的不可用」（无同期信息价/无该档/归属不符）
   排除：无用量·不计（该本不用此材料，与匹配无关）
"""
import csv, os, sys, json, hashlib, time
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
DEC=os.path.join(B,r"out\信息价\_gate\覆盖率v3_逐行分解.csv")
T05=os.path.join(B,r"out\reports\表05_全量.json")
books=json.load(open(T05,encoding="utf-8"))
pair=defaultdict(set)
for bk in books:
    proj=str(bk.get("工程") or "").strip()
    for x in (bk.get("行") or []):
        nm=str(x.get("材料") or x.get("名称") or x.get("name") or "").strip()
        s=str(x.get("status") or "")
        if nm: pair[(proj,nm)].add(s)
print("表-05 (工程,材料) 对 %d 个，其中含不可用状态 %d 个"%(
    len(pair), sum(1 for v in pair.values() if any("无用量" not in s and "可算" not in s for s in v))))
rows=[r for r in csv.DictReader(open(DEC,encoding="utf-8-sig")) if str(r["keeps_R3"])=="1"]
print("覆盖率命中 %d 行（CITY %d / PROV %d）"%(len(rows),
      sum(1 for r in rows if r["hit_scope"]=="CITY"), sum(1 for r in rows if r["hit_scope"]=="PROV")))
def cls(states):
    if any("无同期信息价" in s for s in states): return "B1_表05判库里无价"
    if any("无该档" in s for s in states): return "B2_表05判本市无该档"
    if any("归属不符" in s for s in states): return "B3_表05判非本市口径"
    if all("无用量" in s for s in states): return "A_无用量·与匹配无关"
    if any("可算" in s for s in states): return "OK"
    return "C_其他:"+"/".join(sorted(states))[:20]
found=defaultdict(list); matched=0
for r in rows:
    k=(r["project"].strip(), r["name"].strip())
    if k not in pair: continue
    matched+=1
    c=cls(pair[k])
    found[c].append(r)
print("能对到表-05 同本同名的命中行 %d / %d"%(matched,len(rows)))
print("\n分类：")
for c,v in sorted(found.items(), key=lambda x:-len(x[1])):
    print("   %-28s %3d 行"%(c,len(v)))
red=[r for c,v in found.items() if c.startswith("B") for r in v]
print("\n真分叉（红）%d 行："%len(red))
byc=Counter((c) for c,v in found.items() if c.startswith("B") for _ in v)
for c,n in byc.most_common(): 
    names=Counter(r["name"].strip() for r in found[c])
    print("   %-26s %3d 行 ｜ %s"%(c,n,"、".join("%s×%d"%(k,v) for k,v in names.most_common(6))))
print("\n按桶拆真分叉：")
for scope in ("CITY","PROV"):
    sr=[r for r in red if r["hit_scope"]==scope]
    cc=Counter(cls(pair[(r["project"].strip(), r["name"].strip())]) for r in sr)
    print("   %s %3d 行 ｜ %s"%(scope,len(sr),"、".join("%s×%d"%(k[:14],v) for k,v in cc.most_common())))
    nm=Counter(r["name"].strip() for r in sr)
    print("      主要材料：%s"%"、".join("%s×%d"%(k[:16],v) for k,v in nm.most_common(5)))
print("\n断言：%s"%("PASS 无分叉" if not red else "FAIL 真分叉 %d 行"%len(red)))
