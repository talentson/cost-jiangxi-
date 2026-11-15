# -*- coding: utf-8 -*-
"""验收 2021 期解析结果：逐页行数、缺列分布、可疑行、随机抽样。"""
import csv
import random
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")
CSV = r"D:\dsh\计价软件\out\信息价\csv_2021\2021-01.csv"
rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
print("rows", len(rows))

per_page = Counter(int(r["页码"]) for r in rows)
print("pages_with_rows", len(per_page))
counts = sorted(per_page.items())
print("per_page(前30)", counts[:30])
print("per_page(后20)", counts[-20:])
print("行数<10 的页", {p: n for p, n in per_page.items() if n < 10})

names = Counter(r["材料名称"] for r in rows)
print("distinct name", len(names))
print("top names", names.most_common(10))

sections = Counter(r["分节"] for r in rows)
print("sections", len(sections))
for k, v in sections.most_common(12):
    print("   ", k, v)

print("\n缺规格样例:")
for r in [x for x in rows if not x["规格型号"]][:8]:
    print("   p%s %s | %s | %s | %s" % (r["页码"], r["序号"], r["材料名称"], r["单位"], r["价格"]))

print("\n可疑行（名称含数字/过长/价格异常）:")
bad = [r for r in rows if any(ch.isdigit() for ch in r["材料名称"]) and len(r["材料名称"]) > 20]
for r in bad[:8]:
    print("   p%s | %s | %s | %s" % (r["页码"], r["材料名称"][:40], r["单位"], r["价格"]))

print("\n随机 15 行:")
random.seed(7)
for r in random.sample(rows, 15):
    print("   p%-4s seq=%-4s %-28s %-20s %-4s %-10s %s" % (
        r["页码"], r["序号"], r["材料名称"][:26], r["规格型号"][:18], r["单位"], r["价格"], r["税率"]))
