# -*- coding: utf-8 -*-
"""v6：页标题抽城市支持两种句式
   A「XX市新增部分地材信息参考价」  B「XX市各（县、市）工程常用材料价格汇总表」
   命中 B 的页，city 归该市、证据来源=页标题；判全省的页另记"""
import csv, json, os, re, sys
from collections import defaultdict, Counter
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"; G=os.path.join(B,r"out\信息价\_gate")
OCR=os.path.join(B,r"out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl")
CITIES=("南昌","九江","景德镇","萍乡","新余","鹰潭","赣州","吉安","宜春","抚州","上饶")
head=defaultdict(str); ybands=defaultdict(list)
for line in open(OCR,encoding="utf-8"):
    try: d=json.loads(line)
    except: continue
    try: pg=int(float(str(d.get("page")).strip()))
    except: continue
    t=(d.get("text") or "").strip()
    if not t: continue
    ybands[pg].append((d.get("y0") or 0, d.get("x0") or 0, t))
PAT_A=re.compile(r"(%s)市新增部分地材"%("|".join(CITIES)))
PAT_B=re.compile(r"(%s)市各.{0,8}县.{0,8}市.{0,24}汇总表"%("|".join(CITIES)))
# 标题可能在页面任意位置（实测 y≈220~250，不在页顶）：整页拼进来
for pg in ybands:
    head[pg]=" ".join(t for _,_,t in sorted(ybands[pg], key=lambda x:(x[0],x[1])))
print("== 两种句式命中 ==")
found={}
for pg in sorted(head):
    h=head[pg]
    a=PAT_A.search(h); b=PAT_B.search(h)
    if a: found[pg]=(a.group(1),"A新增地材")
    elif b: found[pg]=(b.group(1),"B县市汇总表")
for pg,(c,k) in sorted(found.items()):
    print("   p%-4s %-8s %s"%(pg,c,k))
print("   合计 %d 页（A %d ／ B %d）"%(len(found),
      sum(1 for v in found.values() if v[1].startswith("A")), sum(1 for v in found.values() if v[1].startswith("B"))))
# 全省句
prov=[]
for pg in sorted(head):
    h=head[pg]
    if "全省" in h and ("汇总表" in h or "材料价格" in h): prov.append(pg)
print("   全省句式页：",prov)
# 更新 v5 -> v6
rows=list(csv.DictReader(open(os.path.join(G,"L3L4_列名城市映射_v5.csv"),encoding="utf-8-sig")))
upd=0
for r in rows:
    pg=int(r["页"])
    if pg in found:
        c,k=found[pg]
        if r["页标题城市"]!=c or r["城市证据来源"]!="页标题":
            r["页标题城市"]=c; r["城市证据来源"]="页标题(句式%s)"%k; upd+=1
    elif pg in prov:
        r["页标题城市"]="全省"; r["城市证据来源"]="页标题(全省句式)"; upd+=1
p6=os.path.join(G,"L3L4_列名城市映射_v6.csv")
with open(p6,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print("\n已更新 %d 页 -> %s"%(upd,p6))
single=[r for r in rows if r["页版式"]=="竖版单市"]
ev=[r for r in single if r["城市证据来源"].startswith("页标题")]
print("竖版单市 %d 页 ｜ 有页标题证据 %d 页 ｜ 无 %d 页（%s）"%(
    len(single),len(ev),len(single)-len(ev),[r["页"] for r in single if not r["城市证据来源"].startswith("页标题")]))
L5=[r for r in rows if r["判定v3"].startswith("L5")]
print("可同城校验（有城市证据）合计 %d 页 = 竖版%d + L5 %d"%(len(ev)+len(L5),len(ev),len(L5)))
print("\n县区表页的市级归属：")
for r in rows:
    if r["页版式"]=="县区表":
        print("   p%-4s 页标题城市=%-6s 来源=%s"%(r["页"],r["页标题城市"] or "(空)",r["城市证据来源"]))
