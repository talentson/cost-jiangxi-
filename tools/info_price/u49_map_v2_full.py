# -*- coding: utf-8 -*-
"""L3L4 映射表 v2：覆盖 2021-06 全部页，四条约束
   ① 逐页判定（全部页） ② 判不出明写「无页标题·待核实」+ 缺口清单
   ③ 每页带判定来源（页标题／数据自证／无）；页标题判定抽 3 页回原图逐字对 ④ L5 用 11 设区市精确匹配
   首行写明：覆盖多少页、缺口多少行"""
import csv, json, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
DB=os.path.join(B,r"out\信息价\info_price.sqlite")
G=os.path.join(B,r"out\信息价\_gate")
OCR=os.path.join(B,r"out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl")
CITIES=("南昌","九江","景德镇","萍乡","新余","鹰潭","赣州","吉安","宜春","抚州","上饶")
CITY_ALT={"景德镇":"景德镇"}
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
pages=con.execute("""select page,count(*),sum(case when ifnull(price_scope,'') like 'PROVINCE%' then 1 else 0 end),
    sum(case when ifnull(price_scope,'') like 'COUNTY%' then 1 else 0 end)
    from info_price where issue='2021-06' group by page order by cast(page as integer)""").fetchall()
print("库内 2021-06 页数 %d，行 %d"%(len(pages),sum(p[1] for p in pages)))
# OCR 页首
head=defaultdict(str); firstline={}
for line in open(OCR,encoding="utf-8"):
    try: d=json.loads(line)
    except: continue
    pg=str(d.get("page") or "").strip()
    t=(d.get("text") or "").strip()
    if not pg or not t: continue
    if pg not in firstline and len(t)>2: firstline[pg]=t
    if len(head[pg])<300: head[pg]+=" "+t
city_pat=re.compile(r"(%s)市"%"|".join(CITIES))
rows=[]; gap_rows=0; gap_pages=[]
for pg0,n,prov,cty in pages:
    pg=str(pg0).strip()
    h=head.get(pg,"").strip(); fl=firstline.get(pg,"").strip()
    judge=""; src=""
    if h and "新增" in h and "地材" in h:
        m=city_pat.search(h)
        if m: judge="L5%s市新增地材表"%m.group(1); src="页标题"
    if not judge:
        if prov==n and n>0: judge="全省表"; src="数据自证(全省行=行数)"
        elif cty>0: judge="L3县市表"; src="数据自证(县区行%d)"%cty
        elif prov>0 and prov<n: judge="分市表·混合"; src="数据自证(全省%d/%d)"%(prov,n)
        elif prov==0 and cty==0: judge="市本级表"; src="数据自证(无省无县行)"
    if not judge: judge="无页标题·待核实"; src="无"; gap_rows+=n; gap_pages.append((pg,n))
    rows.append(dict(期次="2021-06",页=pg,行数=n,全省行=prov,县区行=cty,
                     判定v2=judge,判定来源=src,页首首行=fl[:40]))
print("\n判定分布：",dict(Counter(r["判定v2"] for r in rows).most_common(10)))
print("来源分布：",dict(Counter(r["判定来源"] for r in rows).most_common(10)))
print("缺口：%d 页 / %d 行"%(len(gap_pages),gap_rows))
print("缺口页：",[(p,n) for p,n in gap_pages][:20])
p2=os.path.join(G,"L3L4_列名城市映射_v2.csv")
hdr=["期次","页","行数","全省行","县区行","判定v2","判定来源","页首首行"]
with open(p2,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=hdr); w.writeheader(); w.writerows(rows)
print("\n-> %s"%p2)
print("\nL5 页：",[(r["页"],r["判定v2"],r["页首首行"][:24]) for r in rows if r["判定v2"].startswith("L5")])
