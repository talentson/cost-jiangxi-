# -*- coding: utf-8 -*-
"""按 unit_norm='m2' 重算口径（对齐 Chief 的 1,722/82），并对 2021-06 期逐页判：
   B 拌合物类：同页同名存在 m3 行 -> 改 m3（页内自证）
   A 成品件类：不动
   无自证：不动，标待核实"""
import sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con=sqlite3.connect(DB); cur=con.cursor()
base="""from info_price where ifnull(usable,1)=1 and ifnull(unit_norm,'')='m2'
        and (name like '%砼%' or name like '%混凝土%' or name like '%砂浆%')"""
tot=cur.execute("select count(*) "+base).fetchone()[0]
tot6=cur.execute("select count(*) "+base+" and issue='2021-06'").fetchone()[0]
print("unit_norm=m2 砼/砂浆：全库 %d 行 ｜ 2021-06 %d 行"%(tot,tot6))
def kind(nm):
    if any(k in nm for k in ("盲道板","隔墙板","空心板","轻质","陶粒","装配式","预制","板")):
        return "A成品件"
    return "B拌合物"
rows=cur.execute("select id,name,spec,unit,unit_norm,price,city,page "+base+" and issue='2021-06' order by page,seq").fetchall()
byp=defaultdict(list)
for r in rows: byp[r[7]].append(r)
print("\n2021-06 逐页：")
plan=[]
for p,v in sorted(byp.items(), key=lambda x:-len(x[1])):
    kc=Counter(kind(x[1]) for x in v)
    print("\n p%-4s %2d 行 ｜ %s"%(p,len(v),"、".join("%s%d"%(a,b) for a,b in kc.most_common())))
    for r in v[:4]:
        sib=cur.execute("""select unit,count(*) from info_price where issue='2021-06' and page=? and name=?
            group by unit order by 2 desc""",(p,r[1])).fetchall()
        print("     id=%s %-22s %-8s %8.2f %-6s ｜同页同名单位 %s"%(r[0],r[1][:22],r[4],r[5],r[6],sib))
    for r in v:
        if kind(r[1])!="B拌合物": continue
        has_m3=cur.execute("""select count(*) from info_price where issue='2021-06' and page=? and name=?
            and ifnull(unit_norm,'')='m3'""",(p,r[1])).fetchone()[0]
        if has_m3: plan.append((r,p,has_m3))
print("\n可改（B 类 ∧ 同页同名有 m3 自证）：%d 行"%len(plan))
for r,p,n in plan[:8]: print("   p%-4s id=%s %-20s %s %.2f（同页同名 m3 %d 行）"%(p,r[0],r[1][:20],r[4],r[5],n))
if plan:
    for r,p,n in plan:
        cur.execute("""update info_price set unit='m3', unit_norm='m3',
            unit_fix=?, struct_suspect=1, struct_reason='OCR_UNIT_CONFUSION' where id=?""",
            ("m2→m3：p%s 同页同名存在 m3 行 %d 条，页内自证 ³/² 误认"%(p,n), r[0]))
    con.commit()
    print("\n已改 %d 行（struct_reason=OCR_UNIT_CONFUSION）"%len(plan))
left=cur.execute("select count(*) "+base+" and issue='2021-06'").fetchone()[0]
print("2021-06 剩余 unit_norm=m2 砼/砂浆 %d 行"%left)
