# -*- coding: utf-8 -*-
"""统计真实工程的「可组价率」：清单有多少能给出历史套法（≥1 / ≥2 套）。"""
import sqlite3
import sys

sys.path.insert(0, r"D:\dsh\计价软件")
sys.path.insert(0, r"D:\dsh\计价软件\_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
from tools.engine.plan_price import plans_for  # noqa: E402

PROJ = r"D:\dsh\计价软件\out\proj2017_demo\project.db"
con = sqlite3.connect(f"file:{PROJ}?mode=ro", uri=True)
codes = [r[0] for r in con.execute("SELECT code FROM boq_item ORDER BY id")]
con.close()
have1 = have2 = 0
spreads = []
for code in codes:
    plans = plans_for(code)
    if plans:
        have1 += 1
    if len(plans) >= 2:
        have2 += 1
    if len(plans) >= 2:
        costs = [float(p.cost) for p in plans]
        spreads.append(max(costs) / min(costs) if min(costs) > 0 else 0)
print(f"清单 {len(codes)} 条：有历史套法 {have1} 条（{have1/len(codes):.1%}），"
      f"≥2 套法 {have2} 条（{have2/len(codes):.1%}）")
if spreads:
    spreads.sort()
    print("多套法直接费离散（max/min）：中位 %.1f 倍，最大 %.1f 倍"
          % (spreads[len(spreads)//2], spreads[-1]))
