# -*- coding: utf-8 -*-
"""v8：「城市证据来源」分三档，只有前两档可作证据，第三档单列待核
   档1 页标题  ：页面命中 A~E 句式（带市名或明判全省）
   档2 章节名  ：页首是全省册的章节标题（如「六、油漆、化工五金及其它」「市政材料」）
   档3 数据自证（排除法）：仅凭“无市行无县行”推出 -> 待核，不得当证据"""
import csv, json, os, re, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"; G=os.path.join(B,r"out\信息价\_gate")
OCR=os.path.join(B,r"out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl")
blocks=defaultdict(list)
for line in open(OCR,encoding="utf-8"):
    try: d=json.loads(line)
    except: continue
    try: pg=int(float(str(d.get("page")).strip()))
    except: continue
    t=(d.get("text") or "").strip()
    if t: blocks[pg].append((d.get("y0") or 0, t))
CHAPTER=re.compile(r"^[一二三四五六七八九十]+、")
def chapter_of(pg):
    for y,t in sorted(blocks[pg])[:6]:
        if CHAPTER.match(t) or t in ("市政材料","机械设备租赁"): return t
    return ""
rows=list(csv.DictReader(open(os.path.join(G,"L3L4_列名城市映射_v7.csv"),encoding="utf-8-sig")))
c=Counter(); pend=[]
for r in rows:
    pg=int(r["页"]); src=r["城市证据来源"]
    if src.startswith("页标题"):
        r["证据档位"]="1页标题"; r["可作证据"]="是"
    elif chapter_of(pg):
        r["证据档位"]="2章节名"; r["可作证据"]="是（仅限全省册内页，不提供城市）"
        r["页首章节"]=chapter_of(pg)
    else:
        r["证据档位"]="3数据自证（排除法）"; r["可作证据"]="否·待核"
        pend.append(r)
    c[r["证据档位"]]+=1
for r in rows: r.setdefault("页首章节","")
p8=os.path.join(G,"L3L4_列名城市映射_v8.csv")
with open(p8,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print("证据档位分布：",dict(c))
print("\n档3（排除法·不得当证据）%d 页，行数合计 %d："%(len(pend),sum(int(r["行数"]) for r in pend)))
print("   前 12 页：",[(r["页"],r["行数"],r["页版式"]) for r in pend[:12]])
print("\n档2 章节名页 %d 页："%sum(1 for r in rows if r["证据档位"].startswith("2")))
for r in [x for x in rows if x["证据档位"].startswith("2")][:8]:
    print("   p%-4s 章节=%r"%(r["页"],r.get("页首章节","")))
print("\n-> %s"%p8)
