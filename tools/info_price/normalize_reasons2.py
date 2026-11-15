# -*- coding: utf-8 -*-
"""把原因码归一到六项互斥桶：
   ① 旧分布离群（超P1-3MAD）→ 恢复 usable=1（新口径不阻断）
   ② 单位类原因按原文单位重判：空或 '/' → UNIT_MISSING；非空认不出 → UNIT_WRONG
   ③ 其余保持（CITY_UNKNOWN / 序号连带列错位 / 硬错误）
"""
import sqlite3, sys
from collections import Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
cur = con.cursor()

n1 = cur.execute("""update info_price set usable=1, review_flag='PRICE_OUTLIER_REVIEW'
                    where usable=0 and suspect_reason like '超P1-3MAD%'""").rowcount
print("恢复旧分布离群排除 %d 行" % n1)

rows = [dict(r) for r in cur.execute("""select id,ifnull(unit,'') unit from info_price
        where usable=0 and ifnull(hard_error,'')=''
        and ifnull(suspect_reason,'') in ('UNIT_MISSING','UNIT_WRONG')""")]
fix, cnt = [], Counter()
for r in rows:
    raw = (r["unit"] or "").strip()
    code = "UNIT_MISSING" if (not raw or raw in {"/", "-", "—", "无"}) else "UNIT_WRONG"
    fix.append((code, r["id"]))
    cnt[code] += 1
cur.executemany("update info_price set suspect_reason=? where id=?", fix)
con.commit()
print("单位类原因重判 %d 行：%s" % (len(fix), dict(cnt)))

print("\n全库 usable=0 原因分布：")
for k, v in cur.execute("""select case when ifnull(hard_error,'')<>'' then 'HARD'
        else ifnull(suspect_reason,'(空)') end k, count(*) from info_price
        where usable=0 group by k order by 2 desc"""):
    print("   %-24s %d" % (k, v))
print("no_reason：%d" % cur.execute("""select count(*) from info_price where usable=0
      and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''""").fetchone()[0])
con.close()
