# -*- coding: utf-8 -*-
import sqlite3

con = sqlite3.connect(r"D:\dsh\计价软件\out\gld_derived.sqlite")
c = con.cursor()
tabs = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
print("material_price 表存在:", "material_price" in tabs)
cols = [r[1] for r in c.execute("PRAGMA table_info(material_swap_pool)")]
print("四列在位:", [x for x in ("source_level", "source_ref", "tax_included", "valid_until") if x in cols])
con.close()

p = r"D:\dsh\计价软件\out\projects\real\白改黑-合盛路\project.db"
con = sqlite3.connect(p)
print("合盛路 version_info:")
for r in con.execute("SELECT ver,label,gf,tax,total FROM version_info ORDER BY ver"):
    print("  ", r)
con.close()
