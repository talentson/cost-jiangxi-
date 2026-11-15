# -*- coding: utf-8 -*-
"""拌合物改池（Chief 2026-11-14 裁定：现在改 493 行，不等 p122）
   ① 反向检验：从被排除的板类抽 3 行，看同页是否确有 m3（若有 -> 排除是必要的，否则会被误改）
   ② 按 页内自证（同页同名存在 m3）改 493 行 m2->m3
   ③ 打 usable 前后分布；输出改动清单 CSV"""
import csv, os, sqlite3, sys
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"; G=os.path.join(B,r"out\信息价\_gate")
DB=os.path.join(B,r"out\信息价\info_price.sqlite")
con=sqlite3.connect(DB); cur=con.cursor()
before=dict(cur.execute("select ifnull(usable,1),count(*) from info_price group by 1").fetchall())
# ① 反向检验
print("== ① 反向检验：被排除的板类是否同页有 m3 ==")
plates=cur.execute("""select id,issue,page,name from info_price where ifnull(unit_norm,'')='m2'
    and ifnull(usable,1)=1 and (name like '%板%' or name like '%砌块%' or name like '%砖%')""").fetchall()
seen=set(); shown=0
for iid,iss,pg,nm in plates:
    k=(iss,pg,nm)
    if k in seen: continue
    seen.add(k)
    n=cur.execute("""select count(*) from info_price where issue=? and page=? and name=? and ifnull(unit_norm,'')='m3'""",k).fetchone()[0]
    if shown<3:
        print("   %s p%-4s %-22s 同页同名 m3 行数=%d %s"%(iss[:10],pg,nm[:22],n,"** 若按自证会被误改" if n>0 else "（无 m3，排除后也无影响）"))
        shown+=1
    if shown>=3: break
# ② 改 493
rows=cur.execute("""select id,issue,page,name from info_price where ifnull(unit_norm,'')='m2'
    and ifnull(usable,1)=1 and (name like '%砼%' or name like '%混凝土%' or name like '%砂浆%')
    and name not like '%板%' and name not like '%砌块%' and name not like '%砖%'""").fetchall()
byp=defaultdict(list)
for r in rows: byp[(r[1],r[2],r[3])].append(r[0])
plan=[]
for k,ids in byp.items():
    n=cur.execute("""select count(*) from info_price where issue=? and page=? and name=? and ifnull(unit_norm,'')='m3'""",k).fetchone()[0]
    if n>0:
        for i in ids: plan.append((i,k[0],k[1],k[2],n))
print("\n== ② 改池 ==")
print("   计划改 %d 行（%d 组）"%(len(plan),len({(p[1],p[2],p[3]) for p in plan})))
cur.executemany("""update info_price set unit='m3', unit_norm='m3',
    unit_fix=?, struct_suspect=1, struct_reason='OCR_UNIT_CONFUSION',
    spec_note=ifnull(spec_note,'')||'；拌合物按 m3：同页同名存在 m3 行 %d 条，判 ³/² 误认'
    where id=?""", [("m2→m3：%s p%s 同页同名 m3 %d 行"%(p[1][:10],p[2],p[4]),p[0]) for p in plan])
con.commit()
after=dict(cur.execute("select ifnull(usable,1),count(*) from info_price group by 1").fetchall())
print("   已改 %d 行"%(len(plan)))
print("   usable 改前 %s ｜ 改后 %s ｜ %s"%(before,after,"PASS 未变" if before==after else "FAIL 变了"))
p=os.path.join(G,"拌合物改池_493行_清单.csv")
with open(p,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f); w.writerow(["id","期次","页","材料名","同页同名m3行数"])
    for i,iss,pg,nm,n in plan: w.writerow([i,iss,pg,nm,n])
print("   -> %s"%p)
left=cur.execute("""select count(*) from info_price where ifnull(unit_norm,'')='m2' and ifnull(usable,1)=1
    and (name like '%砼%' or name like '%混凝土%' or name like '%砂浆%')
    and name not like '%板%' and name not like '%砌块%' and name not like '%砖%'""").fetchone()[0]
print("   剩余砼/砂浆 m2：%d 行（= 231 行无自证那批）"%left)
