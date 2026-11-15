# -*- coding: utf-8 -*-
"""TQ-38 ④ 落地：把「表注/串格文字」落进 unit 列的 128 行标成 COLUMN_SHIFT。

纪律（TQ-38 原文）：
- ④ 类不硬给单位，整行判 COLUMN_SHIFT 待修；
- ②（n²/mmm2）与 ③（C20/C25/C30 等）另有修法，**本脚本不动**，只报数；
- 改前/改后各打一次 usable 分布，证明没有"顺带放行进池"。

用法：
  python u40_mark_column_shift.py            # 只报数（dry-run）
  python u40_mark_column_shift.py --apply    # 落库（先自己备份 DB）
"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
APPLY = "--apply" in sys.argv

NOTE_HINTS = ("公里", "泵", "费", "、", "单价", "面漆", "底漆", "桥梁用")
NOTE_EXACT = {"千", "n", "DMM7.5", "1、泵送费22"}
GRADE_RE = ("C20", "C25", "C30", "C15", "C35", "C40")
UNIT_CONFUSE = ("n²", "n2", "mmm2", "m3m3", "DMM")

con = sqlite3.connect(DB)
cur = con.cursor()


def dist(tag):
    rows = cur.execute(
        "select ifnull(usable,-1), count(*) from info_price where trim(ifnull(unit_norm,''))='' group by 1 order by 1"
    ).fetchall()
    print(f"  [{tag}] usable 分布（unit_norm 空）: {dict(rows)}")
    tot = cur.execute("select count(*) from info_price where trim(ifnull(unit_norm,''))=''").fetchone()[0]
    print(f"  [{tag}] unit_norm 空合计: {tot}")


print("== 改前 ==")
dist("before")

rows = cur.execute(
    "select id, name, ifnull(unit,''), ifnull(unit_norm,'') from info_price where trim(ifnull(unit_norm,''))=''"
).fetchall()

buckets = {"note": [], "grade": [], "confuse": [], "other": []}
for rid, name, unit, _norm in rows:
    u = (unit or "").strip()
    if any(g == u for g in GRADE_RE):
        buckets["grade"].append(rid)
    elif any(c in u for c in UNIT_CONFUSE):
        buckets["confuse"].append(rid)
    elif u in NOTE_EXACT or any(h in u for h in NOTE_HINTS) or (len(u) >= 8 and any("\u4e00" <= ch <= "\u9fff" for ch in u)):
        buckets["note"].append(rid)
    else:
        buckets["other"].append(rid)

for k, v in buckets.items():
    print(f"  {k}: {len(v)} 行")
print("  样本（note）:", [r for r in buckets['note'][:5]])

if APPLY and buckets["note"]:
    cols = [d[1] for d in cur.execute("PRAGMA table_info(info_price)")]
    if "struct_reason" not in cols:
        cur.execute("ALTER TABLE info_price ADD COLUMN struct_reason TEXT")
    cur.executemany(
        "update info_price set struct_suspect=1, struct_reason=coalesce(nullif(struct_reason,''),'COLUMN_SHIFT') where id=?",
        [(r,) for r in buckets["note"]],
    )
    con.commit()
    print(f"  已标 COLUMN_SHIFT: {len(buckets['note'])} 行")

print("== 改后 ==")
dist("after")
if APPLY:
    n = cur.execute(
        "select count(*) from info_price where struct_reason='COLUMN_SHIFT'"
    ).fetchone()[0]
    print("  struct_reason='COLUMN_SHIFT' 合计:", n)
    up = cur.execute(
        "select count(*) from info_price where struct_reason='COLUMN_SHIFT' and usable=1"
    ).fetchone()[0]
    print("  其中 usable=1:", up)
con.close()
