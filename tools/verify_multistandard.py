# -*- coding: utf-8 -*-
"""多套标准支撑矩阵自检：定额序列 × 分册、清单库、计算规则。"""
import sqlite3

DB = r"D:\dsh\计价软件\out\gld.sqlite"
c = sqlite3.connect(DB)
print("表 =", [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")])
print("索引数 =", c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'").fetchone()[0])
print("")
print("== 定额序列 × 分册（norm_item）")
for s, b, n in c.execute("SELECT series, book, COUNT(*) FROM norm_item GROUP BY series, book ORDER BY series, book"):
    print("  %-22s %-46s %6d" % (s or "(空)", b[:44], n))
print("")
print("== 清单库（clause）")
for lib, n in c.execute("SELECT lib, COUNT(*) FROM clause GROUP BY lib"):
    print("  %-46s %6d" % (lib[:44], n))
print("")
print("== 清单计算规则（bq_rule）")
for std, n in c.execute("SELECT standard, COUNT(*) FROM bq_rule GROUP BY standard"):
    print("  %-16s %6d" % (std, n))
print("")
print("== standard_registry")
for d, k, n in c.execute("SELECT domain, standard_key, record_count FROM standard_registry ORDER BY domain, standard_key"):
    print("  %-12s %-46s %6d" % (d, str(k)[:44], n))
print("")
print("== 跨版本同名核对（同一清单编码在 2013 与 2024 都有规则？）")
r = c.execute("""SELECT a.code, COUNT(DISTINCT a.standard) FROM bq_rule a GROUP BY a.code HAVING COUNT(DISTINCT a.standard)>1""").fetchall()
print("  两版共有的编码数 =", len(r), " 例:", [x[0] for x in r[:6]])
c.close()
