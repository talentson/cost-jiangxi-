# -*- coding: utf-8 -*-
"""① p24 按 Chief 定案改三列：price_scope='NON_MATERIAL' / usable=0 / spec_note 保留；city 不动
   ② 「分市·待核实」110 行拆两档：市级已定·县区待定（city_parent 有值）／市县级均待定"""
import csv, os, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"; G=os.path.join(B,r"out\信息价\_gate")
con=sqlite3.connect(os.path.join(B,r"out\信息价\info_price.sqlite")); cur=con.cursor()
def dist(): return dict(cur.execute("select ifnull(usable,1),count(*) from info_price group by 1").fetchall())
def prov(): return cur.execute("""select count(*) from info_price where issue='2021-06'
    and ifnull(price_scope,'') like 'PROVINCE%' and ifnull(usable,1)=1 and price>0""").fetchone()[0]
b_u, b_p = dist(), prov()
print("改前 usable %s ｜ 省价桶 %d"%(b_u,b_p))
n=cur.execute("""update info_price set price_scope='NON_MATERIAL', usable=0,
    spec_note=ifnull(spec_note,'')||'；非材料价（施工机械台班租赁），price_scope=NON_MATERIAL 已被两桶排除'
    where issue='2021-06' and page='24'""").rowcount
con.commit()
a_u, a_p = dist(), prov()
print("已改 p24 %d 行（city 保持 '%s'）"%(n, cur.execute("select city from info_price where issue='2021-06' and page='24' limit 1").fetchone()[0]))
print("改后 usable %s ｜ 省价桶 %d ｜ 差 %d（应 -24）"%(a_u,a_p,b_p-a_p))
print("表-05 金额不受影响（usable=0 不进合计）——属验收规则①")
# ② 110 行拆分
rows=cur.execute("""select id,page,city,ifnull(city_parent,'') from info_price
    where issue='2021-06' and city='分市·待核实'""").fetchall()
has=[r for r in rows if r[3]]; no=[r for r in rows if not r[3]]
print("\n「分市·待核实」%d 行拆分："%len(rows))
print("   市级已定·县区待定 %d 行（city_parent 有值）：%s"%(len(has),dict(Counter(r[3] for r in has))))
print("   市县级均待定      %d 行（无 city_parent）"%len(no))
p=os.path.join(G,"分市待核实_两档拆分.csv")
with open(p,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f); w.writerow(["id","页","city","city_parent","档位"])
    for r in has: w.writerow([r[0],r[1],r[2],r[3],"市级已定·县区待定"])
    for r in no: w.writerow([r[0],r[1],r[2],"","市县级均待定"])
print("   -> %s"%p)
