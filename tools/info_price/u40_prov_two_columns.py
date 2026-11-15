# -*- coding: utf-8 -*-
"""PROV 分叉两列（用名称口径判，不用池名直查）：
   ② 有兜底未命中：表-05 侧名称（归一/剥(综合)后）在库里**能精确对上** PROVINCE 省价行 -> 表-05 缺陷
   ① 无兜底对象  ：对不上任何省价名 -> 名称/别名缺口（覆盖率靠别名映射命中，表-05 没有该映射）
"""
import csv, os, re, sys, sqlite3, json
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
DEC=os.path.join(B,r"out\信息价\_gate\覆盖率v3_逐行分解.csv")
T05=os.path.join(B,r"out\reports\表05_全量.json")
DB=os.path.join(B,r"out\信息价\info_price.sqlite")
sys.path.insert(0, os.path.join(B,"tools","engine"))
import info_price as M
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
prov_names={}
for iid,nm,sp,pr in con.execute("""select id,name,ifnull(spec,''),price from info_price
        where issue='2021-06' and ifnull(usable,1)=1 and price>0
        and ifnull(price_scope,'') like 'PROVINCE%'"""):
    prov_names.setdefault(M.norm(nm), []).append((iid,nm,sp,pr))
print("库内省价行 %d，归一名称 %d 个"%(sum(len(v) for v in prov_names.values()), len(prov_names)))
books=json.load(open(T05,encoding="utf-8"))
st=defaultdict(set)
for bk in books:
    pj=str(bk.get("工程") or "").strip()
    for x in (bk.get("行") or []):
        nm=str(x.get("name") or "").strip()
        if nm: st[(pj,nm)].add(str(x.get("status") or ""))
rows=[r for r in csv.DictReader(open(DEC,encoding="utf-8-sig")) if str(r["keeps_R3"])=="1"]
red=[r for r in rows if r["hit_scope"]=="PROV" and
     (r["project"].strip(), r["name"].strip()) in st and
     any("无用量" not in s and "可算" not in s for s in st[(r["project"].strip(), r["name"].strip())])]
print("PROV 桶真分叉 %d 行"%len(red))
colA=[]; colB=[]
for r in red:
    nm=r["name"].strip(); n=M.norm(nm); n2=M.strip_comprehensive(n)
    if n in prov_names or n2 in prov_names: colB.append(r)
    else: colA.append(r)
print("\n② 有兜底未命中（表-05 名称在库内能对上省价行）%d 行"%len(colB))
for k,v in Counter(r["name"].strip() for r in colB).most_common(8): print("     %-22s %d"%(k[:22],v))
print("\n① 名称对不上任何省价行（覆盖率靠别名/子串命中，表-05 无此映射）%d 行"%len(colA))
for k,v in Counter(r["name"].strip() for r in colA).most_common(10): print("     %-22s %d  ｜ 覆盖率命中名=%s"%(
    k[:22],v,Counter(r["info_name"].strip() for r in colA if r["name"].strip()==k).most_common(1)[0][0][:20]))
out=os.path.join(B,r"out\信息价\_gate\PROV分叉_兜底两列_v2.csv")
with open(out,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f); w.writerow(["列","工程","池材料","覆盖率命中名","info_id","表05状态"])
    for lab,lst in (("①名称对不上",colA),("②有兜底未命中",colB)):
        for r in lst:
            k=(r["project"].strip(), r["name"].strip())
            w.writerow([lab,r["project"],r["name"],r["info_name"],r["info_id"],"/".join(sorted(st.get(k,[])))[:28]])
print("\n-> %s"%out)
print("合计 %d = ①%d + ②%d"%(len(red),len(colA),len(colB)))
