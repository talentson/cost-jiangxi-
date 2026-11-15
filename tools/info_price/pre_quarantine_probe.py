# -*- coding: utf-8 -*-
"""落库前探针：六项怎么数出来的、6 行现状、meta 现值。只读。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
c = sqlite3.connect(DB); cur = c.cursor()
q = lambda s, a=(): cur.execute(s, a).fetchone()[0]

print("== 列 ==")
cols = [r[1] for r in cur.execute("pragma table_info(info_price)")]
print(cols)
print("quarantine_reason 存在:", "quarantine_reason" in cols)

print("\n== hard_error 取值分布 ==")
for v, n in cur.execute("select ifnull(hard_error,'(空)'),count(*) from info_price group by 1 order by 2 desc"):
    print("  %-28r %6d" % (v, n))

print("\n== usable=0 的 suspect_reason 分布 ==")
for v, n in cur.execute("select ifnull(suspect_reason,'(空)'),count(*) from info_price where usable=0 group by 1 order by 2 desc limit 20"):
    print("  %-28r %6d" % (v, n))

print("\n== 六个口径值 ==")
print("  unusable              ", q("select count(*) from info_price where usable=0"))
print("  hard_error 非空        ", q("select count(*) from info_price where ifnull(hard_error,'')<>''"))
print("  hard_error H1/H2/H3    ", q("select count(*) from info_price where hard_error in ('H1','H2','H3')"))
print("  hard 非空且非H5        ", q("select count(*) from info_price where ifnull(hard_error,'')<>'' and ifnull(hard_error,'')<>'H5'"))
print("  UNIT_MISSING           ", q("select count(*) from info_price where usable=0 and ifnull(hard_error,'')='' and suspect_reason='UNIT_MISSING'"))
print("  UNIT_WRONG             ", q("select count(*) from info_price where usable=0 and ifnull(hard_error,'')='' and suspect_reason='UNIT_WRONG'"))
print("  seq 连带               ", q("select count(*) from info_price where usable=0 and ifnull(hard_error,'')='' and suspect_reason='序号连带列错位'"))
print("  CITY_UNKNOWN           ", q("select count(*) from info_price where usable=0 and ifnull(hard_error,'')='' and suspect_reason='CITY_UNKNOWN'"))
print("  无因(usable0无reason)  ", q("select count(*) from info_price where usable=0 and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''"))
print("  注记 H5                ", q("select count(*) from info_price where hard_error='H5'"))

print("\n== 6 行现状 ==")
for i in (203218, 217858, 218835, 527592, 211037, 533030):
    r = cur.execute("""select id,issue,period,page,seq,name,unit,price,city,price_scope,usable,
                       ifnull(hard_error,''),ifnull(suspect_reason,''),ifnull(review_flag,''),ifnull(price_src,'')
                       from info_price where id=?""", (i,)).fetchone()
    print(" ", r)

print("\n== info_meta 关键键 ==")
for k, v in cur.execute("select key,value from info_meta where key in ('quarantined_rows','hard_error_rows','inferred_pending','hard_gate_all','pseudo_rows','usable_rule')"):
    print("  %-18s %s" % (k, v))
c.close()
