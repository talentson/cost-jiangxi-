# -*- coding: utf-8 -*-
import sqlite3
r"""用途：查库内 usable 列分布（取价只认 usable=1，此脚本只读不清数）。
复现：python tools\diag\_probe_usable.py
"""

c = sqlite3.connect(r"file:out\信息价\info_price.sqlite?mode=ro", uri=True)
cols = [r[1] for r in c.execute("pragma table_info(info_price)")]
print("cols =", cols)
if "usable" in cols:
    print("usable=1 全库", c.execute("select count(*) from info_price where usable=1").fetchone()[0])
    print("2021-06 景德镇 CITY usable=1",
          c.execute("select count(*) from info_price where issue='2021-06' and city='景德镇' "
                    "and price_scope like 'CITY%' and usable=1").fetchone()[0])
    q = "select coalesce(reason_code,'(null)') k, count(*) from info_price where usable=0 group by 1 order by 2 desc limit 8"
    if "reason_code" in cols:
        print("usable=0 构成", c.execute(q).fetchall())
