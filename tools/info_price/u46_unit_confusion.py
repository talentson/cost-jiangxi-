# -*- coding: utf-8 -*-
"""① 纠正标签：已改的 m²→m3 行 struct_reason 由 COLUMN_SHIFT 改为 OCR_UNIT_CONFUSION
   ② 全库与 2021-06 期按「成品件 / 拌合物-砌块」拆分统计（只统计，不改判）"""
import sqlite3, sys, re
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con=sqlite3.connect(DB); cur=con.cursor()
n=cur.execute("""update info_price set struct_reason='OCR_UNIT_CONFUSION'
    where struct_reason='COLUMN_SHIFT' and unit_fix like 'm2→m3%'""").rowcount
con.commit()
print("① 标签纠正：%d 行 COLUMN_SHIFT -> OCR_UNIT_CONFUSION"%n)
FINISHED=("盲道板","隔墙板","空心板","板","瓦","砖","砌块","栏杆","盖板","井盖","管","桩")
def kind(nm):
    if any(k in nm for k in ("盲道板","隔墙板","空心板","轻质","陶粒","板")):
        return "A 成品件·m²可能正确"
    if any(k in nm for k in ("砼","混凝土","砂浆")):
        return "B 拌合物·应为m3"
    return "C 其他"
def stat(where, label):
    rows=cur.execute("""select id,name,unit,price,page,issue from info_price
        where ifnull(usable,1)=1 and unit='m²' and (name like '%砼%' or name like '%混凝土%' or name like '%砂浆%')
        """+where).fetchall()
    c=Counter(kind(r[1]) for r in rows)
    print("\n%s：%d 行 ｜ %s"%(label,len(rows),"、".join("%s %d"%(k,v) for k,v in c.most_common())))
    return rows
allrows=stat("", "全库 m² 砼/砂浆")
r6=stat(" and issue='2021-06'", "2021-06 期")
print("\n2021-06 期按页：")
byp=defaultdict(list)
for r in r6: byp[r[4]].append(r)
for p,v in sorted(byp.items(), key=lambda x:-len(x[1])):
    k=Counter(kind(x[1]) for x in v)
    print("   p%-4s %2d 行 ｜ %s ｜ 例：%s"%(p,len(v),"、".join("%s%d"%(kk[0],n) for kk,n in k.most_common()),
          "、".join(x[1][:10] for x in v[:3])))
print("\n全库按名称 Top12：")
for nm,c in Counter(r[1] for r in allrows).most_common(12):
    print("   %-24s %4d ｜ %s"%(nm[:24],c,kind(nm)))
