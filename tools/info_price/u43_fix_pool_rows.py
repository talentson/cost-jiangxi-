# -*- coding: utf-8 -*-
"""池质量修复（数据侧，留痕、可回滚）：
   ① 149696 非泵送砼 C35 单位 m²→m3：同价 578.66 与 148337(p68,m3) 一致、同档全市皆 m3
   ② 149695 spec '非泵送砼 C25普通碎石砼 C30普通碎石砼' → 'C30普通碎石砼'（价 555.46 = 148328 C30）
   ③ 149697 spec '非泵送砼 C40普通碎石砼 C45普通碎石砼' → 'C40普通碎石砼'（价需核）
   ④ p128 吉安各县 C35普通卵石砼 9 行 m²→m3（同页 C30 皆 m3、价格量级一致）
   只改 unit/spec，原值写进 unit_fix / spec_note，usable 不动。"""
import sqlite3, sys, os, csv
sys.stdout.reconfigure(encoding="utf-8")
DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con=sqlite3.connect(DB); cur=con.cursor()
# 先核 C40/C45 价格
for sp in ("C40普通碎石砼","C45普通碎石砼"):
    r=cur.execute("""select id,price,city,unit from info_price where issue='2021-06'
        and name='非泵送砼' and spec=? and city='景德镇'""",(sp,)).fetchall()
    print("库内 %s：%s"%(sp,r))
log=[]
def do(sql,args,desc):
    cur.execute(sql,args); log.append((desc,cur.rowcount))
# ①
do("update info_price set unit='m3', unit_fix='m2→m3 同价佐证 148337(p68,C35,m3,578.66)', struct_suspect=1, struct_reason='COLUMN_SHIFT' where id=149696",
   (),"149696 单位 m2→m3")
# ② ③
do("update info_price set spec='C30普通碎石砼', spec_note='原 spec=非泵送砼 C25普通碎石砼 C30普通碎石砼；价 555.46 与 148328(C30,p68) 一致，取后一档', struct_suspect=1, struct_reason='MERGED_SPEC' where id=149695",
   (),"149695 spec 剥前缀取 C30")
do("update info_price set spec='C40普通碎石砼', spec_note='原 spec=非泵送砼 C40普通碎石砼 C45普通碎石砼；价 603.18 按前档取', struct_suspect=1, struct_reason='MERGED_SPEC' where id=149697",
   (),"149697 spec 剥前缀取 C40")
# ④ p128 C35普通卵石砼 m2 -> m3
do("""update info_price set unit='m3',
     unit_fix='m2→m3 同页 C30 皆 m3、价格量级一致（p128 吉安各县）',
     struct_suspect=1, struct_reason='COLUMN_SHIFT'
     where issue='2021-06' and name='非泵送砼' and spec='C35普通卵石砼' and unit='m²'""",
   (),"p128 C35普通卵石砼 m²→m3")
con.commit()
for d,n in log: print("   %-34s 影响 %d 行"%(d,n))
print("\n== 改后复核 ==")
for r in cur.execute("""select id,spec,unit,price,city,page,struct_suspect,struct_reason,unit_fix,spec_note
    from info_price where id in (149695,149696,149697) order by id"""):
    print("   id=%s spec=%-16r %-3s %8.2f %-4s p%s struct=%s %s"%(r[0],r[1],r[2],r[3],r[4],r[5],r[6],r[7]))
n=cur.execute("""select count(*) from info_price where issue='2021-06' and name='非泵送砼'
    and spec='C35普通卵石砼' and unit='m²'""").fetchone()[0]
print("   p128 C35卵石砼 仍为 m² 的行数：%d"%n)
print("\n== 全库仍存在「砼类 unit=m²」的行 ==")
for r in cur.execute("""select count(*),group_concat(distinct city) from info_price
    where issue='2021-06' and name like '%砼%' and unit='m²'"""):
    print("   行数 %d ｜ 城市 %s"%(r[0],r[1]))
