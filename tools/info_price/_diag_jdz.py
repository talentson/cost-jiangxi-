# -*- coding: utf-8 -*-
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
c.row_factory = sqlite3.Row
q = """select page,name,ifnull(spec,'') spec,unit,price,ifnull(hard_error,'') he,
              ifnull(suspect_reason,'') sr
       from info_price
       where issue='2021-06' and price_scope='CITY_市本级' and city like '%景德镇%' and usable=0"""
rows = list(c.execute(q))
print("景德镇市本级 usable=0：%d 行" % len(rows))
for r in rows:
    print("  p%s %-22s %-10s 单位%-6r 价%-9s %s %s"
          % (r["page"], r["name"][:22], r["spec"][:10], r["unit"], r["price"], r["he"], r["sr"]))
