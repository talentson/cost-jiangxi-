# -*- coding: utf-8 -*-
"""验证「只按 book 查」是否已走索引（回应计价引擎 的唯一遗留）。"""
import sqlite3

DB = r"D:\dsh\计价软件\out\gld.sqlite"
c = sqlite3.connect(DB)
print("索引数 =", c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'").fetchone()[0])
print("索引清单 =", [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%' ORDER BY name")])
for q in ["SELECT COUNT(*) FROM norm_item WHERE book='江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)'",
          "SELECT COUNT(*) FROM material WHERE book='江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)'",
          "SELECT COUNT(*) FROM norm_item WHERE code='1-1'",
          "SELECT COUNT(*) FROM norm_item WHERE series='' AND book='江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)' AND code='1-1'"]:
    plan = [r[-1] for r in c.execute("EXPLAIN QUERY PLAN " + q)]
    print("  %-46s -> %s" % (q[:44], plan))
