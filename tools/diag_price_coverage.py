# -*- coding: utf-8 -*-
"""合盛路 v2 的 111 个材料编码：池命中/有价/无价，无价按 price_status 归因。"""
import os
import sqlite3
from collections import Counter

ROOT = r"D:\dsh\计价软件"
PROJ = os.path.join(ROOT, "out", "projects", "real", "白改黑-合盛路", "project.db")
POOL = os.path.join(ROOT, "out", "gld_derived.sqlite")

con = sqlite3.connect(PROJ)
codes = [r[0] for r in con.execute(
    "SELECT DISTINCT code FROM resource_version WHERE ver='v2' AND code IS NOT NULL")]
con.close()
print("合盛路 v2 材料编码:", len(codes), " 样例:", codes[:5])

p = sqlite3.connect(POOL)
pc = p.cursor()
hit = {}
for code in codes:
    rows = pc.execute("SELECT member_code, price, price_status, price_source "
                      "FROM material_swap_pool WHERE member_code=?", (code,)).fetchall()
    if rows:
        hit[code] = rows
print("池中命中:", len(hit), "/", len(codes), "= %.1f%%" % (100.0 * len(hit) / len(codes)))

with_price = [c for c, rs in hit.items() if any((r[1] or 0) > 0 for r in rs)]
print("其中有价:", len(with_price), "/", len(codes), "= %.1f%%" % (100.0 * len(with_price) / len(codes)))

print("")
print("== 无价命中行按 price_status 分布（取每码优先级最高的状态）")
st = Counter()
for code, rs in hit.items():
    if any((r[1] or 0) > 0 for r in rs):
        continue
    # 该码所有行的状态
    for s in {r[2] for r in rs}:
        st[s] += 1
for s, n in st.most_common():
    print("   %-28s %d" % (s, n))

print("")
print("== 无价样例 10 条（编码/状态/来源）")
shown = 0
for code, rs in hit.items():
    if any((r[1] or 0) > 0 for r in rs):
        continue
    r = rs[0]
    print("   %-14s 价=%-8s %-24s 源=%s" % (code, r[1], r[2], (r[3] or "")[:50]))
    shown += 1
    if shown >= 10:
        break

print("")
print("== 池内总体：有价/无价按 status")
for s, n in pc.execute("""SELECT price_status, COUNT(*) FROM material_swap_pool
                          GROUP BY price_status ORDER BY COUNT(*) DESC"""):
    print("   %-28s %d" % (s, n))
p.close()
