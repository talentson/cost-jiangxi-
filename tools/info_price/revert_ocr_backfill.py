# -*- coding: utf-8 -*-
"""撤销本轮 OCR 回填的 price_src 标记（9 行，价格未变，仅去掉误导性来源标记）。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
cur = con.cursor()
n = cur.execute("select count(*) from info_price where price_src='OCR_REPAIR'").fetchone()[0]
cur.execute("update info_price set price_src=NULL where price_src='OCR_REPAIR'")
con.commit()
print(f"已撤销 {n} 行的 price_src='OCR_REPAIR' 标记（价格未变，hard_error 未动）")
print("剩余 OCR_REPAIR:", cur.execute("select count(*) from info_price where price_src='OCR_REPAIR'").fetchone()[0])
con.close()
