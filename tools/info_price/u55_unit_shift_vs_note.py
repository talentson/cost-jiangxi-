# -*- coding: utf-8 -*-
"""对齐测试四分类：③串格(UNIT_MAP_ERR/COLUMN_SHIFT) 与 ④表注串列(TABLE_NOTE_SHIFT) 分开标
   判据：unit 含「、」「。」或长度≥6 或含明显叙述词 -> 表注；否则 -> 串格
   全程不碰 usable，改前改后各打一次分布"""
import re, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con=sqlite3.connect(DB); cur=con.cursor()
before=dict(cur.execute("select ifnull(usable,1),count(*) from info_price group by 1").fetchall())
rows=cur.execute("""select id,name,unit,unit_norm from info_price
    where ifnull(unit_norm,'')='' or ifnull(unit_norm,'') in ('/','n²','mmm2')""").fetchall()
print("待分类 %d 行"%len(rows))
NOTE_HINT=("、","。","超过","高层","泵送费","单价（","限额")
def is_note(u):
    t=(u or "").strip()
    # 只按叙述特征判表注；长度不作判据（HRB400Φ8、DMM7.5 是型号串格，不是表注）
    return any(h in t for h in NOTE_HINT)
c3=[]; c4=[]; rest=[]
for iid,nm,u,un in rows:
    t=(u or "").strip()
    if not t or t=="/": rest.append(iid); continue
    if t in ("n²","mmm2"): rest.append(iid); continue
    (c4 if is_note(t) else c3).append((iid,t))
print("③串格 %d 行 ｜ ④表注 %d 行 ｜ 其余(空区/已修) %d 行"%(len(c3),len(c4),len(rest)))
if c3:
    cur.executemany("""update info_price set struct_suspect=1, struct_reason='UNIT_MAP_ERR',
        spec_note=ifnull(spec_note,'')||? where id=?""",
        [('；unit 列为 %s 串格，需移入 spec 或补单位'%t, i) for i,t in c3])
if c4:
    cur.executemany("""update info_price set struct_suspect=1, struct_reason='TABLE_NOTE_SHIFT',
        spec_note=ifnull(spec_note,'')||? where id=?""",
        [('；unit 列为表注文字 %r 串入，整行待修（不得强补单位）'%t, i) for i,t in c4])
con.commit()
print("已标：③ UNIT_MAP_ERR %d ｜ ④ TABLE_NOTE_SHIFT %d"%(len(c3),len(c4)))
after=dict(cur.execute("select ifnull(usable,1),count(*) from info_price group by 1").fetchall())
print("\nusable 改前 %s ｜ 改后 %s ｜ %s"%(before,after,"PASS 未变" if before==after else "FAIL 变了"))
print("\n③ 串格值样例：",dict(Counter(t for _,t in c3).most_common(8)))
print("④ 表注值样例：",dict(Counter(t for _,t in c4).most_common(6)))
print("\nstruct_reason 分布：",dict(cur.execute("select ifnull(struct_reason,''),count(*) from info_price where struct_suspect=1 group by 1 order by 2 desc").fetchall()))
