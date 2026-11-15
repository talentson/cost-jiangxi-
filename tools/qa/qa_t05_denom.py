# -*- coding: utf-8 -*-
import json, glob, os, hashlib, datetime
ROOT = r"D:\dsh\计价软件"
files = [p for p in sorted(glob.glob(os.path.join(ROOT,"out","projects","real","白改黑-*","out","表-05_主要材料及价差_*.json")))
         if "验证" not in os.path.basename(p)]
keys = ["需计价行","已匹配行","未匹配行","可算行","待核实行","单位待核实行","无用量行"]
S = {k:0 for k in keys}
print(f"{'本':<12}" + "".join(f"{k:>10}" for k in keys) + "  sha8")
for p in files:
    d=json.load(open(p,encoding="utf-8"))
    name=os.path.basename(p).replace("表-05_主要材料及价差_","").replace(".json","")
    h=hashlib.sha256(open(p,"rb").read()).hexdigest()[:8]
    print(f"{name:<12}" + "".join(f"{str(d.get(k)):>10}" for k in keys) + f"  {h}")
    for k in keys:
        v=d.get(k)
        if isinstance(v,int): S[k]+=v
print(f"{'合计':<12}" + "".join(f"{S[k]:>10}" for k in keys))
print("\n匹配率 = 已匹配/需计价 = %.4f%%" % (100.0*S["已匹配行"]/S["需计价行"] if S["需计价行"] else 0))
print("可算/已匹配 = %.4f" % (S["可算行"]/S["已匹配行"] if S["已匹配行"] else 0))
