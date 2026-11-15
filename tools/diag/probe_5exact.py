# -*- coding: utf-8 -*-
"""诊断：5 条名称精确命中为何全部落空。逐条打印拦截原因 + 池子构成。"""
r"""用途：报「某材料一条都没命中」时先跑它——逐条打印拦截原因 + 候选池跨几个城市。
2026-11-11 靠它定位「_scope_of 不校验 city → 11 市市本级价混一池 → 全落不取中位」。
复现：python tools\diag\probe_5exact.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "..", "engine"))
from info_price import InfoPrice, norm  # noqa: E402

CITY = "景德镇"
PERIOD = "2021-06"
TARGETS = [
    ("碎石(综合)", "", "m3"),
    ("柴油", "0#", "kg"),
    ("电", "", "kw/h"),
    ("水", "", "m3"),
    ("中砂", "", "m3"),
]

ip = InfoPrice()
print("db      =", ip.path)
print("rows    =", ip.n_rows, "periods =", len(ip.periods()))
print("pmap    =", ip._pmap.get(PERIOD))

# 池子里到底有几个城市的同名行
con = ip._con()
print("\n-- price_scope=CITY_市本级 按城市分布（2021-06）--")
for r in con.execute(
        "select city, count(*) from info_price where issue=? and price_scope='CITY_市本级' "
        "group by city order by 2 desc", (PERIOD,)):
    print("   %s\t%d" % (r[0], r[1]))
con.close()

print("\n-- 逐条 lookup（当前代码）--")
for name, spec, unit in TARGETS:
    got = ip.lookup(PERIOD, name, spec=spec, unit=unit, city=CITY,
                    price_basis="ex_tax", scopes=("CITY",))
    print("%-10s spec=%-4s unit=%-5s -> price=%s" % (name, spec or "-", unit, got.get("price")))
    print("           reason=%s" % got.get("reason"))
    print("           matched_by=%s  scope=%s" % (got.get("matched_by"), got.get("price_scope")))

print("\n-- 池子构成：CITY 口径下同名候选中跨了几个城市 --")
con = ip._con()
for name, spec, unit in TARGETS:
    rows = [dict(r) for r in con.execute(
        "select name,spec,unit,city,price_scope,price,page from info_price "
        "where issue=? and price_scope like 'CITY%' and name=?", (PERIOD, name))]
    cities = {}
    for r in rows:
        cities.setdefault(r["city"], []).append(r["price"])
    print("  %-10s 同名行 %d，跨城市 %d：%s" % (
        name, len(rows), len(cities),
        "; ".join("%s=%s" % (k, v) for k, v in sorted(cities.items()))[:200]))
