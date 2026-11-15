# -*- coding: utf-8 -*-
"""消灭「无因排除」：usable=0 且 hard_error / suspect_reason 皆空的行，按证据补原因码。
判据顺序：city UNKNOWN → CITY_UNKNOWN；推断单位 → UNIT_MISSING/UNIT_WRONG；
其余无证据 → 恢复 usable=1（没有理由就不该排除）。
"""
import sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
cur = con.cursor()

rows = [dict(r) for r in cur.execute("""select id,price_scope,ifnull(unit_src,'') src,unit_norm,
        price from info_price where usable=0 and ifnull(hard_error,'')=''
        and ifnull(suspect_reason,'')=''""")]
print("无因排除 %d 行" % len(rows))
cnt = Counter(); fix, restore = [], []
for r in rows:
    if r["price_scope"] == "UNKNOWN":
        fix.append(("CITY_UNKNOWN", r["id"])); cnt["CITY_UNKNOWN"] += 1
    elif r["src"].startswith("推断"):
        code = "UNIT_MISSING" if not r["unit_norm"] else "UNIT_WRONG"
        fix.append((code, r["id"])); cnt[code] += 1
    else:
        restore.append(r["id"]); cnt["恢复可用"] += 1
print("处置：", dict(cnt))
cur.executemany("update info_price set suspect_reason=? where id=?", fix)
cur.executemany("update info_price set usable=1 where id=?", [(i,) for i in restore])
con.commit()

left = cur.execute("""select count(*) from info_price where usable=0
    and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''""").fetchone()[0]
print("处置后仍无因排除：%d 行" % left)
print("全库 usable=1 %d / usable=0 %d"
      % (cur.execute("select count(*) from info_price where usable=1").fetchone()[0],
         cur.execute("select count(*) from info_price where usable=0").fetchone()[0]))
print("usable=0 原因分布：")
for r in cur.execute("""select case when ifnull(hard_error,'')<>'' then 'HARD_ERROR'
                        else ifnull(suspect_reason,'(空)') end k, count(*) c
                        from info_price where usable=0 group by k order by c desc"""):
    print("   %-22s %d" % (r["k"], r["c"]))
con.close()
