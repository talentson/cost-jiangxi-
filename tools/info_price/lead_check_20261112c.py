# -*- coding: utf-8 -*-
"""组长自检2：确认 2021-06 隔离 655 的「五段分解」用的是哪个字段，避免与 suspect_reason 混比。"""
import sqlite3

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
c = con.cursor()
c.execute("select name from pragma_table_info('info_price')")
cols = [r[0] for r in c.fetchall()]
print("columns:", cols)

print("\n=== 2021-06 usable=0 行，按 hard_error 字段分类 ===")
c.execute("""select
  case
    when hard_error is not null and hard_error<>'' then 'H_硬错误('||hard_error||')'
    else 'no_hard'
  end k, count(*) n
from info_price where period='2021-06' and usable=0 group by k order by n desc""")
for r in c.fetchall():
    print("  ", r)

print("\n=== 2021-06 usable=0 且 hard_error 空，按 suspect_reason ===")
c.execute("""select ifnull(suspect_reason,'(null)') r, count(*) n
from info_price where period='2021-06' and usable=0 and (hard_error is null or hard_error='')
group by r order by n desc""")
for r in c.fetchall():
    print("  ", r)

print("\n=== 全库 usable=0 且 hard_error 空，按 suspect_reason ===")
c.execute("""select ifnull(suspect_reason,'(null)') r, count(*) n
from info_price where usable=0 and (hard_error is null or hard_error='')
group by r order by n desc""")
for r in c.fetchall():
    print("  ", r)
con.close()
