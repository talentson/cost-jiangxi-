# -*- coding: utf-8 -*-
"""看 ocr2021_06_repair.csv 里 price_changed=Y 的 85 行实际内容。"""
import csv, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\out\信息价\_gate\ocr2021_06_repair.csv"
rows = list(csv.DictReader(open(P, encoding="utf-8-sig")))
y = [r for r in rows if r["price_changed"] == "Y"]
num = [r for r in y if (r["new_price"] or "").strip().replace(".", "").isdigit()]
print("price_changed=Y %d 行；new_price 是数字 %d；空 %d" % (len(y), len(num), len(y) - len(num)))
print("\n数字样例 10 条：")
for r in num[:10]:
    print("   p%-4s %-20s db=%-8s new=%-8s note=%s" % (r["page"], r["name"][:20], r["db_price"], r["new_price"], r["note"][:30]))
print("\n空值样例 10 条：")
for r in [x for x in y if x not in num][:10]:
    print("   p%-4s %-20s db=%-8s new=%-8r note=%s" % (r["page"], r["name"][:20], r["db_price"], r["new_price"], r["note"][:40]))
print("\nnote 分布：", dict(Counter(r["note"][:24] for r in y)))
