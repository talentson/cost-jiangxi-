# -*- coding: utf-8 -*-
"""同源断言：先校两侧 mtime/sha8，不同源直接 SKIP；同源才判红黄两列。"""
import csv, os, sys, json, hashlib, time
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"
DEC=os.path.join(G,"覆盖率v3_逐行分解.csv")
T05=r"D:\dsh\计价软件\out\reports\表05_全量.json"
def meta(p):
    st=os.stat(p); h=hashlib.sha256(open(p,"rb").read(1<<20)).hexdigest()[:8]
    return dict(path=p, mtime=time.strftime("%m-%d %H:%M:%S", time.localtime(st.st_mtime)), sha8=h.upper())
a,b=meta(DEC),meta(T05)
print("分解件 %s  %s  %.1f KB"%(a["sha8"],a["mtime"],os.path.getsize(DEC)/1024))
print("表-05  %s  %s  %.1f KB"%(b["sha8"],b["mtime"],os.path.getsize(T05)/1024))
books=json.load(open(T05,encoding="utf-8"))
NS=defaultdict(Counter)
for bk in books:
    for x in (bk.get("行") or []):
        nm=str(x.get("材料") or x.get("名称") or x.get("name") or "").strip()
        s=str(x.get("status") or x.get("状态") or "")
        if nm and s: NS[nm][s]+=1
rows=[r for r in csv.DictReader(open(DEC,encoding="utf-8-sig")) if str(r["keeps_R3"])=="1"]
# 同源判定：表-05 早于分解件即为旧口径；若表-05 早于本次匹配器改动(13:00) 一律 SKIP
patched=os.path.getmtime(r"D:\dsh\计价软件\tools\engine\info_price.py")
same = os.path.getmtime(T05) > patched and os.path.getmtime(T05) > os.path.getmtime(DEC) - 3600
print("\n同源判定：匹配器改动 %s ｜ 表-05 %s -> %s"%(
    time.strftime("%m-%d %H:%M:%S", time.localtime(patched)), b["mtime"],
    "同源" if same else "不同源"))
def bado(nm):
    return any("无用量" not in s and "可算" not in s for s in NS.get(nm,{}))
for scope in ("CITY","PROV"):
    sub=[r for r in rows if r["hit_scope"]==scope]
    inter=defaultdict(int)
    for r in sub:
        nm=r["name"].strip()
        if nm in NS and bado(nm): inter[nm]+=1
    tag="判红" if same else "SKIP(不同源·仅参考)"
    print("\n%s 桶 %d 行 -> 交集 %d 名称/%d 行  断言=%s"%(scope,len(sub),len(inter),sum(inter.values()),tag))
    for nm,c in sorted(inter.items(), key=lambda x:-x[1])[:8]:
        print("   %-26s %2d 行 ｜ 表-05: %s"%(nm[:26],c,"/".join(sorted(NS[nm]))[:30]))
