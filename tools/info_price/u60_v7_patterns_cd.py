# -*- coding: utf-8 -*-
"""v7：页标题四句式 A/B/C/D + 非材料识别 E（机械台班租赁）
   处置：C/D 命中页 -> 城市改为页标题市；E 命中页 -> 标非材料，不改 city（移池待准入决策）"""
import csv, json, os, re, sqlite3, sys
from collections import defaultdict, Counter
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"; G=os.path.join(B,r"out\信息价\_gate")
OCR=os.path.join(B,r"out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl")
CITIES=("南昌","九江","景德镇","萍乡","新余","鹰潭","赣州","吉安","宜春","抚州","上饶")
C="|".join(CITIES)
PATS=[("A","新增部分地材",re.compile(r"(%s)市新增部分地材"%C)),
      ("B","县市汇总",re.compile(r"(%s)市各.{0,8}县.{0,8}市.{0,24}汇总表"%C)),
      ("C","地方材料汇总",re.compile(r"(%s)市工程常用地方材料价格汇总表"%C)),
      ("D","园林苗木",re.compile(r"(%s)市中心城区园林苗木"%C)),
      ("E","施工机械台班租赁",re.compile(r"(%s)市.{0,10}施工机械台班租赁"%C))]
blocks=defaultdict(list)
for line in open(OCR,encoding="utf-8"):
    try: d=json.loads(line)
    except: continue
    try: pg=int(float(str(d.get("page")).strip()))
    except: continue
    t=(d.get("text") or "").strip()
    if t: blocks[pg].append(t)
found={}
for pg,ts in blocks.items():
    full=" ".join(ts)
    for tag,name,rx in PATS:
        m=rx.search(full)
        if m: found[pg]=(m.group(1),tag,name); break
for tag in "ABCDE":
    ps=[(pg,v[0]) for pg,v in sorted(found.items()) if v[1]==tag]
    print("句式%s %d 页：%s"%(tag,len(ps),ps))
# 更新映射表
rows=list(csv.DictReader(open(os.path.join(G,"L3L4_列名城市映射_v6.csv"),encoding="utf-8-sig")))
upd=[]
for r in rows:
    pg=int(r["页"])
    if pg in found:
        city,tag,name=found[pg]
        if r["页标题城市"]!=city or not r["城市证据来源"].startswith("页标题"):
            upd.append((r["页"],r["页标题城市"] or "(空)",city,tag,name))
            r["页标题城市"]=city; r["城市证据来源"]="页标题(句式%s%s)"%(tag,name)
p7=os.path.join(G,"L3L4_列名城市映射_v7.csv")
with open(p7,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print("\n更新 %d 页："%len(upd))
for u in upd: print("   p%-4s %-6s -> %-5s 句式%s %s"%u)
# p24 机械台班：标非材料，不改 city
con=sqlite3.connect(os.path.join(B,r"out\信息价\info_price.sqlite")); cur=con.cursor()
before=dict(cur.execute("select ifnull(usable,1),count(*) from info_price group by 1").fetchall())
n=cur.execute("""update info_price set spec_note=ifnull(spec_note,'')||'；页面为「九江市施工机械台班租赁信息参考价」，非材料价，移池待准入决策'
    where issue='2021-06' and page='24'""").rowcount
con.commit()
after=dict(cur.execute("select ifnull(usable,1),count(*) from info_price group by 1").fetchall())
print("\np24 标注非材料 %d 行（未改 city、未改 usable：%s）"%(n,"PASS" if before==after else "FAIL"))
print("-> %s"%p7)
