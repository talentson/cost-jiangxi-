# -*- coding: utf-8 -*-
"""映射表 v3：在 v2 基础上加「页版式」列，并纠正 v2 对横版多市页的误判
   版式判据（机械）：全省行==行数 → 全省表 ｜ 有县区行或城市为县名 → 县区表
                     ｜ distinct 设区市 ≥3 → 横版多市对照 ｜ ==1 → 竖版单市 ｜ 其余 → 待核实"""
import csv, json, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"; G=os.path.join(B,r"out\信息价\_gate")
DB=os.path.join(B,r"out\信息价\info_price.sqlite")
OCR=os.path.join(B,r"out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl")
CITIES=("南昌","九江","景德镇","萍乡","新余","鹰潭","赣州","吉安","宜春","抚州","上饶")
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
pages=con.execute("""select page,count(*),
    sum(case when ifnull(price_scope,'') like 'PROVINCE%' then 1 else 0 end),
    sum(case when ifnull(price_scope,'') like 'COUNTY%' then 1 else 0 end),
    group_concat(distinct city)
    from info_price where issue='2021-06' group by page""").fetchall()
head=defaultdict(str)
for line in open(OCR,encoding="utf-8"):
    try: d=json.loads(line)
    except: continue
    try: pg=int(float(str(d.get("page")).strip()))
    except: continue
    t=(d.get("text") or "").strip()
    if t and len(head[pg])<300: head[pg]+=" "+t
city_pat=re.compile(r"(%s)市"%"|".join(CITIES))
rows=[]
for pg,n,prov,cty,cs in pages:
    pg=str(pg); h=head.get(int(pg),"").strip()
    cities=[c for c in (cs or "").split(",") if c and c not in ("全省","分市·待核实")]
    ncity=len([c for c in cities if c in CITIES])
    # 页标题 → L5
    judge=""; src=""; layout=""
    if h and "新增" in h and "地材" in h:
        m=city_pat.search(h)
        if m: judge="L5%s市新增地材表"%m.group(1); src="页标题"
    # 版式
    if prov==n and n>0: layout="全省表"
    elif cty>0 or (cities and ncity==0): layout="县区表"
    elif ncity>=3: layout="横版多市对照"
    elif ncity==1: layout="竖版单市"
    elif not cities: layout="待核实"
    else: layout="待核实"
    if not judge:
        judge={"全省表":"全省表","县区表":"L3县市表","横版多市对照":"横版多市对照表",
               "竖版单市":"市本级表"}.get(layout,"无页标题·待核实")
        src="数据自证"
    rows.append(dict(期次="2021-06",页=pg,行数=n,全省行=prov,县区行=cty,
                     设区市数=ncity,页版式=layout,判定v3=judge,判定来源=src,
                     页首首行=h[:36]))
print("页版式分布：",dict(Counter(r["页版式"] for r in rows).most_common()))
print("判定v3分布：",dict(Counter(r["判定v3"] for r in rows).most_common()))
print("\n横版多市对照页：",[(r["页"],r["设区市数"],r["行数"]) for r in rows if r["页版式"]=="横版多市对照"])
print("\n被 v3 纠正的页（v2 判市本级表、实为横版）：")
v2={r["页"]:r for r in csv.DictReader(open(os.path.join(G,"L3L4_列名城市映射_v2.csv"),encoding="utf-8-sig"))}
n_fix=0
for r in rows:
    old=v2.get(r["页"],{}).get("判定v2","")
    if old=="市本级表" and r["判定v3"]!="市本级表":
        n_fix+=1
        if n_fix<=12: print("   p%-4s 行%-3d 设区市%d ｜ %s -> %s"%(r["页"],r["行数"],r["设区市数"],old,r["判定v3"]))
print("   共纠正 %d 页"%n_fix)
p3=os.path.join(G,"L3L4_列名城市映射_v3.csv")
with open(p3,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print("\n-> %s"%p3)
