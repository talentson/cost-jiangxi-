# -*- coding: utf-8 -*-
"""修正《价格离群待审清单.csv》的「初判」列（默认族分组过粗，>30× 才记疑似真错），不重跑全量。"""
import csv, os, sys
sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\out\信息价\_gate\价格离群待审清单.csv"
rows = list(csv.DictReader(open(P, encoding="utf-8-sig")))
n = 0
for r in rows:
    want = "疑似真错" if float(r["倍数"]) > 30 else "族分组过粗"
    if r["初判"] != want:
        r["初判"] = want
        n += 1
with open(P, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
from collections import Counter
print("修正 %d 行；新分布 %s" % (n, dict(Counter(r["初判"] for r in rows))))
