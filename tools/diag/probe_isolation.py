# -*- coding: utf-8 -*-
"""查 2021-06 / 2021 全年的 isolation 与「推断单位」分布（只读）。"""
import collections
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
c = sqlite3.connect("file:%s?mode=ro"
                    % os.path.join(WS, "out", "信息价", "info_price.sqlite").replace("\\", "/"),
                    uri=True)
cols = [r[1] for r in c.execute("pragma table_info(info_price)")]
print("cols:", cols)


def q(sql, args=()):
    return c.execute(sql, args).fetchone()[0]


print("2021-06 总行", q("select count(*) from info_price where issue='2021-06'"))
print("2021-06 usable=0", q("select count(*) from info_price where issue='2021-06' and usable=0"))
print("2021 全年 usable=0", q("select count(*) from info_price where issue like '2021-%' and usable=0"))
if "unit_src" in cols:
    print("-- 2021 unit_src 分布 --")
    for r in c.execute("select coalesce(unit_src,'(null)'), count(*) from info_price "
                       "where issue like '2021-%' group by 1 order by 2 desc limit 8"):
        print("   ", r)
if "review_flag" in cols:
    print("-- 2021 review_flag 分布 --")
    for r in c.execute("select coalesce(review_flag,'(null)'), count(*) from info_price "
                       "where issue like '2021-%' group by 1 order by 2 desc limit 8"):
        print("   ", r)
print("-- 2021-06 隔离原因（usable=0）--")
for r in c.execute("select coalesce(suspect_reason,'(null)'), count(*) from info_price "
                   "where issue='2021-06' and usable=0 group by 1"):
    print("   ", r)
