# -*- coding: utf-8 -*-
"""确认 jx_v2.sqlite 的两处缺陷：① quota_rule 里装的是不是 2024 清单规则；② ID 字段全空。"""
import os, sqlite3

DB = r"D:\dsh\计价软件\out\engine\jx_v2.sqlite"
con = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
c = con.cursor()

def cols(t):
    return [r[1] for r in c.execute("PRAGMA table_info(%s)" % t)]

print("== boq_rule 列 =", cols("boq_rule"))
print("   行数 =", c.execute("SELECT COUNT(*) FROM boq_rule").fetchone()[0])
for r in c.execute("SELECT * FROM boq_rule LIMIT 2"):
    print("   样本:", r)
print("")
print("== quota_rule 列 =", cols("quota_rule"))
print("   行数 =", c.execute("SELECT COUNT(*) FROM quota_rule").fetchone()[0])
for r in c.execute("SELECT * FROM quota_rule LIMIT 3"):
    print("   样本:", r)
print("")
print("== borrow_registry 列 =", cols("borrow_registry"))
print("   行数 =", c.execute("SELECT COUNT(*) FROM borrow_registry").fetchone()[0])
for r in c.execute("SELECT * FROM borrow_registry LIMIT 4"):
    print("   样本:", r)
try:
    for r in c.execute("SELECT source_vendor, status, COUNT(*) FROM borrow_registry GROUP BY source_vendor, status"):
        print("   分组:", r)
except Exception as e:
    print("   分组失败:", e)
print("")
print("== quota_book 空 ID 确认")
for r in c.execute("SELECT id, series, book, source_vendor, NormDBSerialID, LibraryID FROM quota_book ORDER BY id"):
    print("  ", r)
con.close()
