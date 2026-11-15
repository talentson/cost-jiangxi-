# -*- coding: utf-8 -*-
"""收尾 2021-06 + 全库：
  ① 恢复「超P1-3MAD」这类旧分布离群排除（不阻断新口径）；
  ② 原因码按原文单位重写：空 → UNIT_MISSING；非空但认不出（n²/n）→ UNIT_WRONG；
  ③ 打 2021-06 的可用/不可用明细。
"""
import sqlite3, sys
from collections import Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
from gate_units import unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
cur = con.cursor()

n = cur.execute("""select count(*) from info_price where usable=0
                   and suspect_reason in ('超P1-3MAD/P99+3MAD')""").fetchone()[0]
cur.execute("""update info_price set usable=1, review_flag='PRICE_OUTLIER_REVIEW'
               where usable=0 and suspect_reason in ('超P1-3MAD/P99+3MAD')""")
print("恢复旧分布离群排除 %d 行（不阻断新口径）" % n)

# 原因码按原文单位重写（只改「单位类」原因，不动序号/城市/硬错误）
rows = [dict(r) for r in cur.execute("""select id,ifnull(unit,'') unit,ifnull(unit_src,'') src,
        ifnull(suspect_reason,'') sr from info_price where usable=0 and ifnull(hard_error,'')=''""")]
fix, cnt = [], Counter()
for r in rows:
    ok, un, why = unit_ok(r["unit"])
    if ok:
        continue
    raw = (r["unit"] or "").strip()
    code = "UNIT_MISSING" if (not raw or raw in {"/", "-", "—", "无"}) else "UNIT_WRONG"
    if r["sr"] != code:
        fix.append((code, r["id"])); cnt["%s→%s" % (r["sr"] or "(空)", code)] += 1
cur.executemany("update info_price set suspect_reason=? where id=?", fix)
con.commit()
print("原因码修正 %d 行：%s" % (len(fix), dict(cnt)))

print("\n== 2021-06 ==")
tot = cur.execute("select count(*) from info_price where issue='2021-06'").fetchone()[0]
u0 = cur.execute("select count(*) from info_price where issue='2021-06' and usable=0").fetchone()[0]
print("   行 %d｜usable=0 %d（%.2f%%）｜usable=1 %d" % (tot, u0, 100.0 * u0 / tot, tot - u0))
c = Counter()
for r in cur.execute("""select case when ifnull(hard_error,'')<>'' then '硬错误'
                        else ifnull(suspect_reason,'(空)') end k, count(*) c
                        from info_price where issue='2021-06' and usable=0 group by k"""):
    c[r["k"]] = r["c"]
for k, v in c.most_common():
    print("   %-18s %d" % (k, v))
print("   无原因：%d" % cur.execute("""select count(*) from info_price where issue='2021-06'
        and usable=0 and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''""").fetchone()[0])

print("\n== 池（景德镇市本级）==")
p = cur.execute("""select count(*) from info_price where issue='2021-06'
                   and price_scope='CITY_市本级' and city like '%景德镇%'""").fetchone()[0]
p1 = cur.execute("""select count(*) from info_price where issue='2021-06'
                    and price_scope='CITY_市本级' and city like '%景德镇%' and usable=1""").fetchone()[0]
print("   池 %d 行｜usable=1 %d｜不可用 %d" % (p, p1, p - p1))

print("\n== 全库 ==")
print("   usable=0 %d｜无因排除 %d"
      % (cur.execute("select count(*) from info_price where usable=0").fetchone()[0],
         cur.execute("""select count(*) from info_price where usable=0 and ifnull(hard_error,'')=''
                        and ifnull(suspect_reason,'')=''""").fetchone()[0]))
con.close()
