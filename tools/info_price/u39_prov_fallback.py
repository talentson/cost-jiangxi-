# -*- coding: utf-8 -*-
"""381 行分两列：① 表-05 无省价兜底能力 ② 有兜底但未命中。
   判据来自产物本身：13 本里是否存在 info_scope 含 PROVINCE 且 status=可算 的行。"""
import csv, os, sys, json
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
DEC=os.path.join(B,r"out\信息价\_gate\覆盖率v3_逐行分解.csv")
T05=os.path.join(B,r"out\reports\表05_全量.json")
DB=os.path.join(B,r"out\信息价\info_price.sqlite")
books=json.load(open(T05,encoding="utf-8"))
scope_status=Counter(); prov_ok_names=set(); prov_any_names=set()
all_rows=[]
for bk in books:
    for x in (bk.get("行") or []):
        sc=str(x.get("info_scope") or ""); st=str(x.get("status") or "")
        nm=str(x.get("name") or "").strip()
        scope_status[(sc or "(空)", st)]+=1
        all_rows.append(x)
        if "PROVINCE" in sc:
            prov_any_names.add(nm)
            if "可算" in st: prov_ok_names.add(nm)
print("表-05 行 %d；info_scope × status 分布（前 12）："%len(all_rows))
for (sc,st),c in scope_status.most_common(12):
    print("   %-18s %-22s %3d"%(sc,st[:22],c))
has_fb=bool(prov_ok_names)
print("\n省价兜底能力判定：%s（PROVINCE 且可算的材料 %d 个：%s）"%(
    "有（产物实证）" if has_fb else "无（13 本无任何 PROVINCE 可算行）",
    len(prov_ok_names), "、".join(list(prov_ok_names)[:5])))
rows=[r for r in csv.DictReader(open(DEC,encoding="utf-8-sig")) if str(r["keeps_R3"])=="1"]
pair=defaultdict(set)
for bk in books:
    pj=str(bk.get("工程") or "").strip()
    for x in (bk.get("行") or []):
        nm=str(x.get("name") or "").strip()
        if nm: pair[(pj,nm)].add(str(x.get("status") or ""))
red=[]
for r in rows:
    if r["hit_scope"]!="PROV": continue
    k=(r["project"].strip(), r["name"].strip())
    if k in pair and any("无用量" not in s and "可算" not in s for s in pair[k]): red.append(r)
print("\nPROV 桶真分叉 %d 行（沿用 u38 口径）"%len(red))
import sqlite3
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
def pool_prov(name):
    return con.execute("""select count(*) from info_price where issue='2021-06' and name=?
        and ifnull(usable,1)=1 and price>0 and ifnull(price_scope,'') like 'PROVINCE%'""",(name,)).fetchone()[0]
colA=[]; colB=[]; colC=[]
for r in red:
    nm=r["name"].strip()
    if nm in prov_ok_names: colB.append(r)        # 表-05 对该材料曾经用过省价并算成
    elif pool_prov(nm)>0: colB.append(r)          # 库里有省价候选，有兜底能力但未走
    else: colA.append(r)                          # 库里也无省价候选 -> 无兜底对象
print("\n两列切分（%s）："%("表-05 有省价兜底" if has_fb else "表-05 无省价兜底路径"))
print("   ① 库里也无省价候选·无兜底对象   %3d 行"%len(colA))
print("   ② 库里有省价候选·有兜底未命中  %3d 行"%len(colB))
for lab,lst in (("①",colA),("②",colB)):
    nm=Counter(r['name'].strip() for r in lst)
    print("   %s 主要材料：%s"%(lab,"、".join("%s×%d"%(k[:18],v) for k,v in nm.most_common(6))))
out=os.path.join(B,r"out\信息价\_gate\PROV分叉_兜底两列.csv")
with open(out,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f); w.writerow(["列","工程","池材料","信息价名","info_id","表05状态","库内省价候选数"])
    for lab,lst in (("①无兜底对象",colA),("②有兜底未命中",colB)):
        for r in lst:
            k=(r["project"].strip(), r["name"].strip())
            w.writerow([lab,r["project"],r["name"],r["info_name"],r["info_id"],"/".join(sorted(pair.get(k,[])))[:30],pool_prov(r["name"].strip())])
print("\n-> %s"%out)
