# -*- coding: utf-8 -*-
"""2026-03 逐项拆解：为什么八项合计比 unusable 多 1。"""
import sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
p = "2026-03"
q = lambda s, a=(p,): c.execute(s, a).fetchone()[0]
print("rows", q("select count(*) from info_price where period=?"),
      "usable0", q("select count(*) from info_price where period=? and usable=0"))
print("hard(H1/2/3)", q("""select count(*) from info_price where period=? and (hard_error like '%H1%'
      or hard_error like '%H2%' or hard_error like '%H3%')"""))
print("note(H5)", q("select count(*) from info_price where period=? and hard_error like '%H5%'"))
print("mixed", q("""select count(*) from info_price where period=? and hard_error like '%H5%'
      and (hard_error like '%H1%' or hard_error like '%H2%' or hard_error like '%H3%')"""))
print("reasons:", dict(c.execute("""select ifnull(suspect_reason,'(空)'),count(*) from info_price
      where period=? and usable=0 and ifnull(hard_error,'')='' group by 1""", (p,))))
print("\n== 可疑行：hard_error 非空 且 suspect_reason 非空 ==")
for r in c.execute("""select id,page,seq,name,unit,price,city,hard_error,suspect_reason,usable
      from info_price where period=? and ifnull(hard_error,'')<>'' and ifnull(suspect_reason,'')<>''
      and ifnull(hard_error,'') not like '%H5%'""", (p,)):
    print("  ", r)
print("\n== hard_error 取值 ==")
for v, n in c.execute("select ifnull(hard_error,'(空)'),count(*) from info_price where period=? group by 1", (p,)):
    print("  %-40r %d" % (v, n))
c.close()
