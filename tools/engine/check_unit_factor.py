# -*- coding: utf-8 -*-
"""定额基价量级体检：单位系数与基价组合是否合理（找可能的单位/基价错位）。

判据（经验）：
  - 系数 ≥ 100 但基价 < 20 元 → 基价可能已是「每单位」却被当「每百单位」
  - 系数 = 1 但基价 > 50000 元 → 基价可能是「每百单位」却按每单位
只报数，不改库。
"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\sjms_quota.sqlite?mode=ro", uri=True)
rows = con.execute("SELECT 编号, 名称, 单位, 单位系数, 基价 FROM quota").fetchall()
con.close()

low = [(no, n, u, f, b) for no, n, u, f, b in rows
       if float(f or 1) >= 100 and b is not None and float(b) < 20]
high = [(no, n, u, f, b) for no, n, u, f, b in rows
        if float(f or 1) == 1 and b is not None and float(b) > 50000]
print(f"quota {len(rows)} 条")
print(f"系数≥100 且基价<20：{len(low)} 条（疑似基价口径偏小）")
for r in low[:5]:
    print("  ", r)
print(f"系数=1 且基价>50000：{len(high)} 条（疑似基价口径偏大）")
for r in high[:5]:
    print("  ", r)
