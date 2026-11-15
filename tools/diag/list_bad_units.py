# -*- coding: utf-8 -*-
"""列出被单位白名单拦下的行（景德镇 CITY + 全期频次），判断哪些是真单位、哪些是脏写法。"""
import collections
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
import info_price as IP  # noqa: E402

c = sqlite3.connect("file:%s?mode=ro"
                    % os.path.join(WS, "out", "信息价", "info_price.sqlite").replace("\\", "/"),
                    uri=True)
print("-- 景德镇 CITY usable=1 但单位不在白名单 --")
for r in c.execute("select name,spec,unit,price,page,seq from info_price "
                   "where issue='2021-06' and city='景德镇' and price_scope like 'CITY%' "
                   "and usable=1"):
    if not IP.unit_ok(r[2]):
        print("   ", r)

print("-- 2021-06 全期 usable=1 非白名单单位 频次 --")
cnt = collections.Counter()
for r in c.execute("select unit from info_price where issue='2021-06' and usable=1"):
    if not IP.unit_ok(r[0]):
        cnt[r[0]] += 1
for k, v in cnt.most_common(25):
    print("   %-8r %d" % (k, v))
