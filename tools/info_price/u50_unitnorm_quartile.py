# -*- coding: utf-8 -*-
"""unit_norm 异常四分类 + 修正：
   ① 空区 ''/'/'
   ② 字符误认 n²/mmm2/mm2/M2 -> m2
   ③ 真列错位：unit 列是强度等级/单价/面漆等串格 -> struct_reason=COLUMN_SHIFT
   ④ 其他（原样保留，列清单）"""
import re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con=sqlite3.connect(DB); cur=con.cursor()
rows=cur.execute("""select id,name,unit,unit_norm,price from info_price
    where ifnull(unit_norm,'')='' or ifnull(unit_norm,'') in ('/','n²','mmm2')""").fetchall()
print("待分桶 %d 行"%len(rows))
STRENGTH=re.compile(r"^C\d{2,3}$")
OCR_MAP={"n²":"m2","mmm2":"m2","mm2":"m2","M2":"m2","㎡":"m2","m²":"m2"}
def cls(u):
    t=(u or "").strip()
    if t in ("","/"): return "①空区"
    if t in OCR_MAP or t.lower() in ("n²","mmm2"): return "②字符误认"
    if STRENGTH.match(t): return "③真列错位·强度等级串位"
    return "④其他"
buckets=defaultdict(list)
for r in rows: buckets[cls(r[2])].append(r)
for k,v in sorted(buckets.items()):
    print("\n%s %d 行"%(k,len(v)))
    for r in v[:6]: print("     id=%s %-22s unit=%-10r norm=%r"%(r[0],r[1][:22],r[2],r[3]))
    print("     unit 值 Top6：",dict(Counter(r[2] for r in v).most_common(6)))
# 修正 ②
n2=0
for r in buckets.get("②字符误认",[]):
    cur.execute("update info_price set unit_norm='m2' where id=?",(r[0],)); n2+=1
# 修正 ③ 标签
n3=0
for r in buckets.get("③真列错位·强度等级串位",[]):
    cur.execute("""update info_price set struct_suspect=1, struct_reason='COLUMN_SHIFT',
        spec_note=ifnull(spec_note,'')||? where id=?""",
        ('；unit 列为强度等级 %s，单位缺失' % r[2], r[0])); n3+=1
con.commit()
print("\n已修：② 字符误认 %d 行 unit_norm→m2 ｜ ③ 强度等级串位 %d 行标 COLUMN_SHIFT"%(n2,n3))
left=cur.execute("select count(*) from info_price where ifnull(unit_norm,'')='' or ifnull(unit_norm,'') in ('/','n²','mmm2')").fetchone()[0]
print("复核：仍异常 %d 行（①空区 + ③已标但 norm 仍空）"%left)
print("\n== 我的 9 行现状（不该被改错）==")
for r in cur.execute("""select id,name,unit,unit_norm,struct_reason from info_price
    where id in (149696,151126,151127,151128,151129)"""):
    print("   id=%s %-14s unit=%s norm=%s reason=%s"%r)
