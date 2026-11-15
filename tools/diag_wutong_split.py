# -*- coding: utf-8 -*-
"""梧桐 v1 负值归因：按「v2 数量是否为空（减项行）」拆 v1 的 Σ量×价。"""
import sqlite3
from decimal import Decimal

DB = r"D:\dsh\计价软件\out\projects\real\白改黑-梧桐大道附属\project.db"
con = sqlite3.connect(DB)
c = con.cursor()

rows = c.execute("""
SELECT a.code, a.name, a.qty, a.budget_price, a.market_price, b.qty
FROM resource_version a LEFT JOIN resource_version b
  ON a.code=b.code AND b.ver='v2'
WHERE a.ver='v1'
""").fetchall()
print("v1 行:", len(rows))

groups = {"减项行(v2 qty 空)": [], "正常行(v2 有量)": []}
for code, name, q1, bud, mkt, q2 in rows:
    key = "减项行(v2 qty 空)" if (q2 is None) else "正常行(v2 有量)"
    groups[key].append((code, name, q1, bud, mkt))

for k, rs in groups.items():
    s_bud = sum((Decimal(str(r[2] or 0)) * Decimal(str(r[3] or 0)) for r in rs), Decimal("0"))
    s_mkt = sum((Decimal(str(r[2] or 0)) * Decimal(str(r[4] or 0)) for r in rs), Decimal("0"))
    print("")
    print("== %s：%d 行" % (k, len(rs)))
    print("   Σ量×预算 = %.2f   Σ量×市价 = %.2f" % (s_bud, s_mkt))
    print("   比率 = %s" % (round(float(s_mkt / s_bud - 1) * 100, 2) if s_bud else "-"))
    print("   均值加权预算价 = %.2f" % (float(s_bud) / sum(float(r[2] or 0) for r in rs) if any(r[2] for r in rs) else 0))

# 只看有量行
allq = [r for r in rows if r[2] is not None and r[2] > 0]
s_bud = sum((Decimal(str(r[2])) * Decimal(str(r[3] or 0)) for r in allq), Decimal("0"))
s_mkt = sum((Decimal(str(r[2])) * Decimal(str(r[4] or 0)) for r in allq), Decimal("0"))
print("")
print("== 全部有量行（%d）: Σ预算 %.2f / Σ市价 %.2f = %s"
      % (len(allq), s_bud, s_mkt, round(float(s_mkt / s_bud - 1) * 100, 2)))
con.close()
