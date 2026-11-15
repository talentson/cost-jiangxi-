# -*- coding: utf-8 -*-
"""v9：章节名抽取改为整页扫描（v8 只看页顶 6 块，漏了 p76/p77）
   章节判据：以「一、」~「十、」开头的块，或命中常见章节词（市政材料/机械设备租赁）
   分档沿用 v8 三档；档3 再扫 OCR 全文是否出现设区市名（出现 -> 提出单列）"""
import csv, json, os, re, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"; G=os.path.join(B,r"out\信息价\_gate")
OCR=os.path.join(B,r"out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl")
CITIES=("南昌","九江","景德镇","萍乡","新余","鹰潭","赣州","吉安","宜春","抚州","上饶")
blocks=defaultdict(list)
for line in open(OCR,encoding="utf-8"):
    try: d=json.loads(line)
    except: continue
    try: pg=int(float(str(d.get("page")).strip()))
    except: continue
    t=(d.get("text") or "").strip()
    if t: blocks[pg].append((d.get("y0") or 0, t))
CHAP=re.compile(r"^[一二三四五六七八九十]+、")
CHAPWORD=("市政材料","机械设备租赁","油漆","化工五金","沥青","水泥","钢材","木材","地方材料")
def chapter_of(pg):
    for y,t in sorted(blocks[pg]):
        if CHAP.match(t): return t
    for y,t in sorted(blocks[pg]):
        if any(w in t for w in CHAPWORD) and len(t)<=24: return t
    return ""
def cities_in(pg):
    full=" ".join(t for _,t in blocks[pg])
    return [c for c in CITIES if (c+"市") in full]
rows=list(csv.DictReader(open(os.path.join(G,"L3L4_列名城市映射_v8.csv"),encoding="utf-8-sig")))
c=Counter(); tier3=[]; misname=[]
for r in rows:
    pg=int(r["页"])
    if r["城市证据来源"].startswith("页标题"):
        r["证据档位"]="1页标题"; r["可作证据"]="是"
    else:
        ch=chapter_of(pg)
        if ch:
            r["证据档位"]="2章节名"; r["可作证据"]="是（全省册内页）"; r["页首章节"]=ch
        else:
            r["证据档位"]="3数据自证（排除法）"; r["可作证据"]="否·待核"
            tier3.append(r)
            cs=cities_in(pg)
            if cs: r["OCR出现市名"]="/".join(cs); misname.append((r["页"],r["行数"],cs,r["页版式"]))
    c[r["证据档位"]]+=1
p9=os.path.join(G,"L3L4_列名城市映射_v9.csv")
for r in rows: r.setdefault("OCR出现市名","")
with open(p9,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print("三档分布：",dict(c))
print("\n档2 章节名页 %d 页："%sum(1 for r in rows if r["证据档位"].startswith("2")))
for r in [x for x in rows if x["证据档位"].startswith("2")][:12]:
    print("   p%-4s %-24r"%(r["页"],r.get("页首章节","")))
print("\n档3 共 %d 页 / %d 行，其中 OCR 全文出现设区市名的 %d 页："%(
    len(tier3),sum(int(r["行数"]) for r in tier3),len(misname)))
for m in misname: print("   p%-4s 行%-4s 市名=%s 版式=%s"%m)
print("\n-> %s"%p9)
