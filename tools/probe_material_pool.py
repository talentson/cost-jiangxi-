# -*- coding: utf-8 -*-
"""看 material_swap_pool 现状：列、行数、price_source/price_status 分布、价格来源文件线索。"""
import sqlite3
import os

DB = r"D:\dsh\计价软件\out\gld_derived.sqlite"
con = sqlite3.connect(DB)
c = con.cursor()
print("== 列")
cols = [r[1] for r in c.execute("PRAGMA table_info(material_swap_pool)")]
print("  ", cols)
print("   行数:", c.execute("SELECT COUNT(*) FROM material_swap_pool").fetchone()[0])
for col in ("price_source", "price_status", "price_unit"):
    if col in cols:
        print("")
        print("== %s 分布" % col)
        for v, n in c.execute('SELECT %s, COUNT(*) FROM material_swap_pool GROUP BY %s ORDER BY COUNT(*) DESC LIMIT 12' % (col, col)):
            print("   %-30r %d" % (v, n))
print("")
print("== 样例 5 行")
for r in c.execute("SELECT * FROM material_swap_pool LIMIT 5"):
    print("   ", r)
con.close()

print("")
print("== 门禁脚本")
p = r"D:\dsh\计价软件\tools\real\material_price_gate.py"
print("   存在:", os.path.exists(p), os.path.getsize(p) if os.path.exists(p) else "")
