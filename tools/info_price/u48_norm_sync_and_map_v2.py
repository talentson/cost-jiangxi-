# -*- coding: utf-8 -*-
"""① unit/unit_norm 双副本一致性：先扫存量，再按 unit 重算 unit_norm（只动两者不一致的行，全留痕）
   ② L3L4 映射表 v2：11 个设区市精确匹配页标题里的「XXX市新增部分地材信息参考价」→ L5；加判定来源列"""
import csv, json, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
DB=os.path.join(B,r"out\信息价\info_price.sqlite")
G=os.path.join(B,r"out\信息价\_gate")
OCR=os.path.join(B,r"out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl")
CITIES=("南昌","九江","景德镇","萍乡","新余","鹰潭","赣州","吉安","宜春","抚州","上饶")
def norm_unit(u):
    s=(u or "").strip().lower().replace("㎡","m2").replace("m²","m2").replace("立方米","m3")
    return s
con=sqlite3.connect(DB); cur=con.cursor()
print("== ① unit / unit_norm 一致性 ==")
bad=[]
for iid,u,un in cur.execute("select id,ifnull(unit,''),ifnull(unit_norm,'') from info_price"):
    if norm_unit(u)!=norm_unit(un): bad.append((iid,u,un))
print("不一致 %d 行 ｜ 样例：%s"%(len(bad), bad[:6]))
cnt=Counter((u,un) for _,u,un in bad)
print("分布 Top8：", dict(cnt.most_common(8)))
if bad:
    for iid,u,un in bad:
        cur.execute("""update info_price set unit_norm=?,
            unit_fix=case when ifnull(unit_fix,'')='' then 'unit_norm 与 unit 不一致，按 unit 重算' else unit_fix end
            where id=?""",(norm_unit(u),iid))
    con.commit()
    print("已按 unit 重算 unit_norm %d 行"%len(bad))
left=[1 for i,u,un in cur.execute("select id,ifnull(unit,''),ifnull(unit_norm,'') from info_price") if norm_unit(u)!=norm_unit(un)]
print("复核：仍不一致 %d 行"%len(left))
print("\n== ② 映射表 v2 ==")
src=os.path.join(G,"L3L4_列名城市映射.csv")
rows=list(csv.DictReader(open(src,encoding="utf-8-sig")))
# 页首标题（2021-06）：取每页前若干块拼起来找城市名+新增地材
pagehead=defaultdict(str)
if os.path.exists(OCR):
    for line in open(OCR,encoding="utf-8"):
        try: d=json.loads(line)
        except: continue
        pg=str(d.get("page") or "")
        t=(d.get("text") or "").strip()
        if pg and t and len(pagehead[pg])<400: pagehead[pg]+=" "+t
pat=re.compile(r"(%s)市"%"|".join(CITIES))
out=[]
for r in rows:
    pg=str(r["页"]); head=pagehead.get(pg,"") if r["期次"]=="2021-06" else ""
    judge=r["判定"]; src_="原映射表"
    if head and ("新增" in head) and ("地材" in head or "参考价" in head):
        m=pat.search(head)
        if m:
            judge="L5%s市新增地材表"%m.group(1); src_="页标题"
    out.append(dict(r, **{"判定v2":judge,"判定来源":src_,"页首摘录":head[:60].strip()}))
p2=os.path.join(G,"L3L4_列名城市映射_v2.csv")
with open(p2,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
print("v2 行 %d ｜ 判定v2 分布：%s"%(len(out),dict(Counter(o["判定v2"] for o in out).most_common(8))))
print("L5 命中页：",[(o["期次"],o["页"],o["判定v2"]) for o in out if o["判定v2"].startswith("L5")][:12])
print("-> %s"%p2)
