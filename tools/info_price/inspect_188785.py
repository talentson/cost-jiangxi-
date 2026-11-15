# -*- coding: utf-8 -*-
"""看 188785/188786 全字段，准备把单位由 T 修为 L（回图已证实原图为 L）。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\信息价\info_price.sqlite?mode=ro", uri=True)
c = con.cursor()
c.execute("select * from info_price where id in (188785,188786)")
cols = [d[0] for d in c.description]
for row in c.fetchall():
    print("-" * 60)
    for k, v in zip(cols, row):
        print(f"  {k:16s} {v!r}")
con.close()
