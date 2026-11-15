# -*- coding: utf-8 -*-
"""核「真错价清单」前若干条：是跨期/跨城市真异常，还是族分组过粗造成的规格差异。

方法：对清单里每行，取 同名称+同规格+同单位 的跨期价格分布，看该行是否离群。
"""
import csv
import sqlite3
import statistics
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
CSV = r"D:\dsh\计价软件\out\信息价\_gate\真错价清单.csv"

rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
print("清单行数", len(rows))
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()

show = rows[:20]
for r in show:
    name, spec, unit = r["名称"], r["规格"], r["原文单位"]
    vals = [x[0] for x in cur.execute(
        """select price from info_price where name=? and spec=? and unit=?
           and usable=1 and price>0""", (name, spec, unit))]
    med = statistics.median(vals) if vals else None
    print(f"\n{r['名称'][:28]} | {spec[:18]} | {unit} | 本行 {r['原文价']} | 族中位 {r['同组中位']} ×{r['倍数']}")
    print(f"   同名称同规格同单位 跨期样本 {len(vals)} 条，中位 {med}，min {min(vals) if vals else None} max {max(vals) if vals else None}")
con.close()
