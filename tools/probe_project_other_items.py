# -*- coding: utf-8 -*-
"""核 13 个真实 project.db 的 other_item 是否有「注」伪行（seq 或 name 任一列）。"""
import os
import glob
import sqlite3

base = r"D:\dsh\计价软件\out\projects\real"
dbs = sorted(glob.glob(os.path.join(base, "*", "project.db")))
print("project.db 数:", len(dbs))
bad_total = 0
for p in dbs:
    con = sqlite3.connect(p)
    c = con.cursor()
    try:
        n = c.execute("SELECT COUNT(*) FROM other_item").fetchone()[0]
    except Exception as e:
        print("  %-14s 无 other_item: %s" % (os.path.basename(os.path.dirname(p)), e))
        con.close(); continue
    # 找出疑似伪行：任一文本列含「此处不汇总」或以注开头
    cols = [r[1] for r in c.execute("PRAGMA table_info(other_item)")]
    textcols = [x for x in cols if x in ("seq", "name", "item_name", "label", "note", "remark")]
    cond = " OR ".join("%s LIKE '%%此处不汇总%%'" % x for x in textcols) if textcols else "0"
    cnt = c.execute("SELECT COUNT(*) FROM other_item WHERE " + cond).fetchone()[0]
    bad_total += cnt
    print("  %-14s rows=%-3d 伪行=%d  cols=%s" % (
        os.path.basename(os.path.dirname(p)), n, cnt, textcols[:6]))
    con.close()
print("合计伪行:", bad_total)
