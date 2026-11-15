# -*- coding: utf-8 -*-
"""诊断梧桐大道附属 v1 resource_version：行数、编码集合、金额、是否串列。"""
import os
import sqlite3
from decimal import Decimal

DB = r"D:\dsh\计价软件\out\projects\real\白改黑-梧桐大道附属\project.db"
con = sqlite3.connect(DB)
c = con.cursor()
cols = [r[1] for r in c.execute("PRAGMA table_info(resource_version)")]
print("resource_version 列:", cols)

for ver in ("v1", "v2", "v3"):
    n = c.execute("SELECT COUNT(*) FROM resource_version WHERE ver=?", (ver,)).fetchone()[0]
    if not n:
        continue
    s = c.execute("""SELECT SUM(qty*budget_price), SUM(qty*market_price),
                            SUM(CASE WHEN qty IS NULL THEN 1 ELSE 0 END),
                            SUM(CASE WHEN budget_price IS NULL THEN 1 ELSE 0 END),
                            SUM(CASE WHEN market_price IS NULL THEN 1 ELSE 0 END)
                     FROM resource_version WHERE ver=?""", (ver,)).fetchone()
    print("%s 行=%d Σ量×预算=%s Σ量×市价=%s null(qty/bud/mkt)=%s/%s/%s"
          % (ver, n, s[0], s[1], s[2], s[3], s[4]))

print("")
print("== 同编码 v1 vs v2 对比（前 8 个有差异的）")
q = """
SELECT a.code, a.name, a.qty, a.budget_price, a.market_price,
       b.qty, b.budget_price, b.market_price
FROM resource_version a JOIN resource_version b
  ON a.code=b.code AND a.ver='v1' AND b.ver='v2'
LIMIT 200
"""
rows = c.execute(q).fetchall()
print("可配对行:", len(rows))
shown = 0
for r in rows:
    code, name, q1, b1, m1, q2, b2, m2 = r
    if (q1 or 0) != (q2 or 0) or (b1 or 0) != (b2 or 0) or (m1 or 0) != (m2 or 0):
        print("  %-12s %-22s | v1 q=%-10s bud=%-8s mkt=%-8s | v2 q=%-10s bud=%-8s mkt=%-8s"
              % (code, (name or "")[:20], q1, b1, m1, q2, b2, m2))
        shown += 1
        if shown >= 8:
            break

print("")
print("== 编码集合差异")
set1 = {r[0] for r in c.execute("SELECT code FROM resource_version WHERE ver='v1'")}
set2 = {r[0] for r in c.execute("SELECT code FROM resource_version WHERE ver='v2'")}
print("  v1 编码 %d，v2 编码 %d，交集 %d，仅v1 %d，仅v2 %d"
      % (len(set1), len(set2), len(set1 & set2), len(set1 - set2), len(set2 - set1)))

print("")
print("== v1 比率分布（market/budget，取前 10）")
for r in c.execute("""SELECT code,name,qty,budget_price,market_price,
                             CASE WHEN budget_price>0 THEN market_price*1.0/budget_price END AS ratio
                      FROM resource_version WHERE ver='v1' AND budget_price>0
                      ORDER BY qty*budget_price DESC LIMIT 10"""):
    print("   %-12s %-20s qty=%-10s bud=%-8s mkt=%-8s ratio=%s"
          % (r[0], (r[1] or "")[:18], r[2], r[3], r[4], round(r[5], 3) if r[5] is not None else None))
con.close()
