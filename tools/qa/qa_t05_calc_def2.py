# -*- coding: utf-8 -*-
import json, glob, os, hashlib, datetime
ROOT = r"D:\dsh\计价软件"
PAT = os.path.join(ROOT,"out","projects","real","white" ) # placeholder unused
files = sorted(glob.glob(os.path.join(ROOT,"out","projects","real","白改黑-*","out","表-05_主要材料及价差_*.json")))
print("文件数", len(files))
known = 13
tot_calc=tot_match=tot_rows=0
for p in files:
    d=json.load(open(p,encoding="utf-8"))
    name=os.path.basename(p).replace("表-05_主要材料及价差_","").replace(".json","")
    h=hashlib.sha256(open(p,"rb").read()).hexdigest()[:8]
    mt=datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime("%H:%M:%S")
    rows=d.get("行") or []
    calc=d.get("可算行"); mat=d.get("已匹配行")
    print(f"{name:<22} 行={len(rows):>3} 可算行={calc} 已匹配={mat} sha={h} mtime={mt}")
    if name in ("合盛路_LIMITED验证","合盛路_通用性验证"): continue
    tot_rows+=len(rows); tot_calc+= (calc if isinstance(calc,int) else 0); tot_match+=(mat if isinstance(mat,int) else 0)
print(f"\n13 本合计：行={tot_rows} 可算行={tot_calc} 已匹配={tot_match}")
