# -*- coding: utf-8 -*-
"""查合盛路 v2 材料里有没有「水」「电」（判断复评后命中数会到 11 还是 12）。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/projects/real/白改黑-合盛路/project.db?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
for kw in ("水", "电"):
    rows = list(cur.execute(
        "select name,unit,qty,budget_price,market_price from resource_version "
        "where ver='v2' and kind='材料' and name like ?", (f"%{kw}%",)))
    print(f"--- 含「{kw}」 {len(rows)} 行 ---")
    for r in rows:
        print("   ", r)
con.close()
