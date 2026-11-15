# -*- coding: utf-8 -*-
"""① 回退 8 行「伪修复」（OCR 新价与库内价相同，price_changed 是误标）；
② 按页识别「源表无单位列」的段，标 suspect_reason='SOURCE_NO_UNIT'（从硬错误分子剔除，计入隔离）。
判据：某页 2021-06 行数 ≥5 且 空单位行占比 ≥50% → 该页源表无单位列。
"""
import sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
cur = con.cursor()

# ① 回退伪修复
n = cur.execute("update info_price set price_src=null, price_ocr_before=null where price_src='OCR_REPAIR'").rowcount
print("回退伪修复 %d 行（新价与库内价相同）" % n)

# ② 按页判「无单位列」
rows = [dict(r) for r in cur.execute("""select id,page,ifnull(unit,'') unit,ifnull(hard_error,'') he
        from info_price where issue='2021-06'""")]
byp = {}
for r in rows:
    d = byp.setdefault(r["page"], {"n": 0, "empty": 0, "ids": []})
    d["n"] += 1
    if not r["unit"].strip() or r["unit"].strip() == "/":
        d["empty"] += 1
        d["ids"].append(r["id"])
nopage = {p: d for p, d in byp.items() if d["n"] >= 5 and d["empty"] / d["n"] >= 0.5}
print("\n判为「源表无单位列」的页：%d 页" % len(nopage))
for p, d in sorted(nopage.items()):
    print("   p%-4s 行%-3d 空单位%-3d 占比 %.0f%%" % (p, d["n"], d["empty"], 100.0 * d["empty"] / d["n"]))
ids = [i for d in nopage.values() for i in d["ids"]]
cur.executemany("""update info_price set usable=0, suspect_reason='SOURCE_NO_UNIT',
                   hard_error=null where id=?""", [(i,) for i in ids])
con.commit()
print("标记 SOURCE_NO_UNIT %d 行" % len(ids))
cur.execute("insert or replace into info_meta(key,value) values(?,?)",
            ("source_no_unit", "2021-06 有 %d 页源表无单位列（分市表/分节表版式），共 %d 行标 "
                               "SOURCE_NO_UNIT：源表未印单位，非解析错误，计隔离、不计硬错误分子" % (len(nopage), len(ids))))
con.commit()

# 现状
print("\n2021-06 现状：")
print("  usable=0 %d" % cur.execute("select count(*) from info_price where issue='2021-06' and usable=0").fetchone()[0])
print("  hard_error %d" % cur.execute("select count(*) from info_price where issue='2021-06' and ifnull(hard_error,'')<>''").fetchone()[0])
print("  SOURCE_NO_UNIT %d" % cur.execute("select count(*) from info_price where issue='2021-06' and suspect_reason='SOURCE_NO_UNIT'").fetchone()[0])
print("  原因分布：", dict((r[0] or "(空)", r[1]) for r in cur.execute("""select case when ifnull(hard_error,'')<>''
        then 'HARD' else ifnull(suspect_reason,'(空)') end k, count(*) c from info_price
        where issue='2021-06' and usable=0 group by k""")))
con.close()
