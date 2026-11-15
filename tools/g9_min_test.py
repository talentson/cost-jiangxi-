# -*- coding: utf-8 -*-
import sqlite3, os
DB = r"D:\dsh\计价软件\out\gld_derived.sqlite"
print("exists", os.path.exists(DB), os.path.getsize(DB))
try:
    con = sqlite3.connect(DB, timeout=10)
    c = con.cursor()
    c.execute("PRAGMA temp_store=MEMORY")
    print("count", c.execute("SELECT COUNT(*) FROM material_swap_pool").fetchone())
    c.execute("UPDATE material_swap_pool SET source_level=NULL WHERE id<=0")
    print("update0 ok")
    c.execute("UPDATE material_swap_pool SET source_level=1 WHERE id<=0")
    print("update1 ok")
    con.commit()
    print("commit ok")
    con.close()
except Exception as e:
    print("ERR:", type(e).__name__, e)
print("dir writable:", os.access(os.path.dirname(DB), os.W_OK))
