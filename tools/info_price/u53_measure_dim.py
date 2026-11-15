# -*- coding: utf-8 -*-
"""measure_dim：由 unit_norm 派生的计量维度（面积/体积/重量/长度/件数/其他/空）
   规则来源：unit_norm 只能是单位的归一形式，名称一律不参与。"""
import sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
DIM={
 "面积":("m2","㎡","m²","n²","mmm2","平方米"),
 "体积":("m3","m³","立方米"),
 "重量":("kg","t","吨","公斤","g"),
 "长度":("m","米","km","延米"),
 "件数":("个","只","块","千块","百块","千","套","根","台","组","副","片","条","支","对","座","樘","件","扇","樘","榀","延长米"),
}
UNIT2DIM={}
for d,us in DIM.items():
    for u in us: UNIT2DIM[u]=d
con=sqlite3.connect(DB); cur=con.cursor()
cols=[r[1] for r in cur.execute("pragma table_info(info_price)")]
if "measure_dim" not in cols:
    cur.execute("alter table info_price add column measure_dim text")
    print("已加列 measure_dim")
rows=cur.execute("select id,ifnull(unit_norm,''),ifnull(unit,'') from info_price").fetchall()
print("待标注 %d 行"%len(rows))
n=0
batch=[]
for iid,un,u in rows:
    src=(un or "").strip() or (u or "").strip()
    d=UNIT2DIM.get(src) or ("空" if not src else "其他")
    batch.append((d,iid)); n+=1
cur.executemany("update info_price set measure_dim=? where id=?", batch)
con.commit()
print("已标注 %d 行"%n)
print("\n维度分布：")
for d,c in cur.execute("select measure_dim,count(*) from info_price group by 1 order by 2 desc"):
    print("   %-6s %7d"%(d,c))
print("\n面积维度里 unit_norm Top6：",dict(cur.execute("select unit_norm,count(*) from info_price where measure_dim='面积' group by 1 order by 2 desc limit 6").fetchall()))
print("\n其他（无法定维度）Top8：",dict(cur.execute("select ifnull(unit_norm,''),count(*) from info_price where measure_dim='其他' group by 1 order by 2 desc limit 8").fetchall()))
