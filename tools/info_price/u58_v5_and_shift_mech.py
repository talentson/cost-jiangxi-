# -*- coding: utf-8 -*-
"""① 映射表 v5：加「页标题城市」「城市证据来源」两列；p123 显式标"单市但无页标题证据"
   ② 318 行 UNIT_MAP_ERR 加 mech 明细列（强度等级/规格型号/用途说明/列标题/待判）"""
import csv, os, re, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"; G=os.path.join(B,r"out\信息价\_gate")
DB=os.path.join(B,r"out\信息价\info_price.sqlite")
CITIES=("南昌","九江","景德镇","萍乡","新余","鹰潭","赣州","吉安","宜春","抚州","上饶")
con=sqlite3.connect(DB); cur=con.cursor()
# ① v5
rows=list(csv.DictReader(open(os.path.join(G,"L3L4_列名城市映射_v4.csv"),encoding="utf-8-sig")))
for r in rows:
    title=r["判定v3"]
    m=re.match(r"L5(.+?)市新增地材表", title)
    if m: r["页标题城市"]=m.group(1); r["城市证据来源"]="页标题"
    else:
        cities=cur.execute("select group_concat(distinct city) from info_price where issue='2021-06' and page=?",(r["页"],)).fetchone()[0] or ""
        cs=[c for c in cities.split(",") if c and c not in ("全省","分市·待核实")]
        if r["页版式"]=="竖版单市" and len(cs)==1:
            r["页标题城市"]=cs[0]; r["城市证据来源"]="数据自证(库内单市，无页标题)"
        elif r["页版式"]=="全省表": r["页标题城市"]="全省"; r["城市证据来源"]="数据自证"
        else: r["页标题城市"]=""; r["城市证据来源"]="无"
p5=os.path.join(G,"L3L4_列名城市映射_v5.csv")
with open(p5,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
single=[r for r in rows if r["页版式"]=="竖版单市"]
ev=[r for r in single if r["城市证据来源"]=="页标题"]
noev=[r for r in single if r["城市证据来源"]!="页标题"]
print("① v5 交付")
print("   需同城校验（竖版单市）%d 页 ｜ 其中有页标题证据 %d 页 ｜ 无页标题证据 %d 页"%(
    len(single), len(ev), len(noev)))
for r in noev: print("      无页标题证据：p%s 库内城市=%s 行数=%s 来源=%s"%(r["页"],r["页标题城市"],r["行数"],r["城市证据来源"]))
all_L5=[r for r in rows if r["判定v3"].startswith("L5")]
print("   加上 L5 %d 页：可同城校验（有城市证据）合计 %d 页"%(len(all_L5), len(ev)+len(all_L5)))
# ② 318 行机制
print("\n② UNIT_MAP_ERR 机制拆分")
def mech(u):
    t=(u or "").strip()
    if re.match(r"^C\d{2,3}$",t): return "强度等级"
    if re.match(r"^HRB\d+",t) or re.match(r"^[A-Z]{2,}\d",t): return "规格型号"
    if t in ("桥梁用","面漆","底漆"): return "用途/部位说明"
    if t in ("单价","千","237"): return "列标题/单价词"
    return "待判"
rs=cur.execute("select id,name,unit from info_price where struct_reason='UNIT_MAP_ERR'").fetchall()
grp=Counter(mech(u) for _,_,u in rs)
print("   ",dict(grp))
for k,v in grp.items():
    ex=[(x[2]) for x in rs if mech(x[2])==k][:5]
    print("      %-10s %3d 行 例：%s"%(k,v,ex))
cur.executemany("update info_price set spec_note=ifnull(spec_note,'')||? where id=?",
    [('；串入字段类型：%s'%mech(u), i) for i,_,u in rs])
con.commit()
print("\n   -> %s"%p5)
