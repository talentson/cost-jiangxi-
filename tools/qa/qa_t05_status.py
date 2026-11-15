# -*- coding: utf-8 -*-
import json, glob, os, collections, hashlib
ROOT=r"D:\dsh\计价软件"
files=[p for p in sorted(glob.glob(os.path.join(ROOT,"out","projects","real","白改黑-*","out","表-05_主要材料及价差_*.json"))) if "验证" not in os.path.basename(p)]
allst=collections.Counter(); tot=0; calcfield=0; sid_rows=0; sid_calc=0
for p in files:
    d=json.load(open(p,encoding="utf-8")); rows=d.get("行") or []
    st=collections.Counter((r.get("status") or "(空)") for r in rows)
    ncalc=sum(v for k,v in st.items() if k=="可算")
    nmatched=d.get("已匹配行")
    name=os.path.basename(p).replace("表-05_主要材料及价差_","").replace(".json","")
    withsid=sum(1 for r in rows if str(r.get("source_id") or "").strip())
    print(f"{name:<12} 行={len(rows):>3} 已匹配={nmatched:>3} status=可算:{ncalc:>3} 差={nmatched-ncalc:+3d}  带sid行={withsid:>3}  " + " ".join(f"{k}={v}" for k,v in st.most_common()))
    allst.update(st); tot+=len(rows); calcfield+=nmatched
    sid_rows+=withsid
    sid_calc+=sum(1 for r in rows if str(r.get("source_id") or "").strip() and (r.get("status")=="可算"))
print("\n合计 行=%d 已匹配=%d 带sid行=%d 其中status可算=%d" % (tot, calcfield, sid_rows, sid_calc))
print("status 分布:", dict(allst))
