# -*- coding: utf-8 -*-
"""查 H5 行的 usable 分布（判断 NOTE_MISREAD 是否全部不可用）。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
print("H5 全部行 usable 分布:", cur.execute(
    "select usable, count(*) from info_price where hard_error like '%H5%' group by 1").fetchall())
print("H5 且不含 H1/H2/H3 的行 usable 分布:", cur.execute(
    "select usable, count(*) from info_price where hard_error like '%H5%' "
    "and not (hard_error like '%H1_%' or hard_error like '%H2_%' or hard_error like '%H3_%') "
    "group by 1").fetchall())
print("usable=0 且 hard_error 空 且 suspect_reason 空:",
      cur.execute("select count(*) from info_price where usable=0 and "
                  "(hard_error is null or hard_error='') and "
                  "(suspect_reason is null or suspect_reason='')").fetchone()[0])
con.close()
