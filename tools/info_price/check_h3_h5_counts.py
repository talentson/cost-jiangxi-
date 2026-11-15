# -*- coding: utf-8 -*-
"""核对 H1/H2/H3 与 H5 的行数（解决 2,302 / 2,305 / 5,240 三个数的关系）。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
q = {
    "hard_error 非空": "hard_error is not null and hard_error<>''",
    "含 H1/H2/H3": "(hard_error like '%H1_%' or hard_error like '%H2_%' or hard_error like '%H3_%')",
    "含 H5": "hard_error like '%H5%'",
    "同时含 H3 与 H5": ("(hard_error like '%H5%') and (hard_error like '%H1_%' or hard_error like '%H2_%' "
                    "or hard_error like '%H3_%')"),
}
for k, w in q.items():
    print(f"{k:16}", cur.execute(f"select count(*) from info_price where {w}").fetchone()[0])
con.close()
