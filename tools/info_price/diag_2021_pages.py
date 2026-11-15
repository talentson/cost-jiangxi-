# -*- coding: utf-8 -*-
"""逐页统计：%块数、小数块数、产出行数，定位漏页。"""
import csv
import importlib.util
import re
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

JSONL = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第1期.ocr.jsonl"
CSV = r"D:\dsh\计价软件\out\信息价\csv_2021\2021-01.csv"
rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
per_page_rows = Counter(int(r["页码"]) for r in rows)
per_page = mod.load_blocks(JSONL)

print("page  pct  dec  rows  header")
for pno in sorted(per_page):
    blocks = per_page[pno]
    pct = sum(1 for b in blocks if mod.TAX_RE.match(b["text"].strip()))
    dec = sum(1 for b in blocks if mod.DEC_RE.match(b["text"].strip()))
    n = per_page_rows.get(pno, 0)
    h = "H" if mod.header_bottom(blocks) is not None else "-"
    flag = ""
    if pct >= 5 and n * 2 < pct:
        flag = "  <== 疑似漏页"
    print(f"{pno:4d} {pct:4d} {dec:4d} {n:5d}  {h}{flag}")
