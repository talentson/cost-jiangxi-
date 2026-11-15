# -*- coding: utf-8 -*-
"""按年统计「已隔离硬错误」（排除 H3_INFERRED_UNIT 推断待验）与推断行数。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
q = """
select substr(period,1,4) y,
       count(*) n,
       sum(case when (hard_error like '%H1_%' or hard_error like '%H2_%'
                      or hard_error like '%H3_UNIT_MISSING%'
                      or hard_error like '%H3_UNIT_UNRECOGNIZABLE%'
                      or hard_error like '%H5_%') then 1 else 0 end) quarantined,
       sum(case when hard_error like '%H3_INFERRED_UNIT%' then 1 else 0 end) inferred
from info_price group by y order by y"""
print(f"{'年':6}{'行数':>8}{'已隔离':>8}{'隔离%':>8}{'推断待验':>9}{'推断%':>8}")
for y, n, qn, inf in cur.execute(q):
    print(f"{y:6}{n:8d}{qn:8d}{qn/n*100:7.3f}%{inf:9d}{inf/n*100:7.3f}%")
con.close()
