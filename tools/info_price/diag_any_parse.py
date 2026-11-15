# -*- coding: utf-8 -*-
"""通用逐页覆盖率诊断：给定 jsonl 与 csv，输出 %块/小数块/产出行数，标出疑似漏页。"""
import csv
import importlib.util
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

jsonl = sys.argv[1]
csvp = sys.argv[2]
rows = list(csv.DictReader(open(csvp, encoding="utf-8-sig")))
per_page_rows = Counter(int(r["页码"]) for r in rows)
per_page = mod.load_blocks(jsonl)
print("csv rows", len(rows), "pages", len(per_page))
leak = []
for pno in sorted(per_page):
    blocks = per_page[pno]
    pct = sum(1 for b in blocks if mod.TAX_RE.match(b["text"].strip()))
    n = per_page_rows.get(pno, 0)
    if pct >= 5 and n * 2 < pct:
        leak.append((pno, pct, n))
print("疑似漏页数", len(leak))
print("漏页(页, %块, 行):", leak)
tot = len(rows)
print("每页行数中位", sorted(per_page_rows.values())[len(per_page_rows) // 2] if per_page_rows else 0)
