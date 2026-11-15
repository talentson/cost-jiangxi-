# -*- coding: utf-8 -*-
"""查那 1 行「真错价·不可修」与 6 行现状、期数。只读。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
print("== suspect_reason='真错价·不可修' ==")
for r in c.execute("""select id,issue,page,seq,name,spec,unit,price,city,price_scope,usable,
                      ifnull(hard_error,''),suspect_reason,ifnull(review_flag,''),ifnull(price_src,'')
                      from info_price where suspect_reason='真错价·不可修'"""):
    print(" ", r)
print("\n== 期数 ==", c.execute("select count(distinct period) from info_price").fetchone()[0])
print("== 行数 ==", c.execute("select count(*) from info_price").fetchone()[0])
print("\n== 6 行 usable ==")
for i in (203218, 217858, 218835, 527592, 211037, 533030):
    print(" ", i, c.execute("select usable from info_price where id=?", (i,)).fetchone())
print("\n== H1/H2/H3 vs 纯H5 ==")
q = lambda s: c.execute(s).fetchone()[0]
print("  hard_error 非空      ", q("select count(*) from info_price where ifnull(hard_error,'')<>''"))
print("  含 H5               ", q("select count(*) from info_price where hard_error like '%H5_NOTE_MISREAD%'"))
print("  含 H1/H2/H3（分子）  ", q("""select count(*) from info_price where hard_error like '%H1%'
        or hard_error like '%H2%' or hard_error like '%H3%'"""))
print("  纯 H5（无 H1/2/3）   ", q("""select count(*) from info_price where hard_error like '%H5_NOTE_MISREAD%'
        and hard_error not like '%H1%' and hard_error not like '%H2%' and hard_error not like '%H3%'"""))
c.close()
