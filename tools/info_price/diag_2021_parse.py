# -*- coding: utf-8 -*-
"""诊断 2021 期解析：逐页表头/锚行/产出，定位漏页与漏行。"""
import importlib.util
import json
import os
import sys
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

JSONL = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第1期.ocr.jsonl"
per_page = mod.load_blocks(JSONL)
print("pages", len(per_page))

hdr_pages = 0
no_hdr = []
rows_per_page = {}
for pno in sorted(per_page):
    blocks = per_page[pno]
    hdr = mod.header_columns(blocks)
    if not hdr:
        no_hdr.append(pno)
        continue
    hdr_pages += 1
    hy1, cols = hdr
    labels = [c[0] for c in cols]
    rows = []
    state = {"section": ""}
    n = mod.parse_page(blocks, "2021-01", pno, "x.pdf", rows, state)
    rows_per_page[pno] = n
    if n <= 3:
        print(f"p{pno} rows={n} cols={labels}")
print("pages_with_header", hdr_pages)
print("pages_without_header", len(no_hdr))
print("no_hdr pages:", no_hdr)
tot = sum(rows_per_page.values())
print("rows_total", tot)
print("pages rows==0:", [p for p, n in rows_per_page.items() if n == 0])
print("pages rows<10:", {p: n for p, n in rows_per_page.items() if n < 10})

# 统计序号列数字块（看是否被当作锚）
pno = sorted(rows_per_page)[0]
blocks = per_page[pno]
hdr = mod.header_columns(blocks)
print("sample header p", pno, hdr[1] if hdr else None)
