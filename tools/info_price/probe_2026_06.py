# -*- coding: utf-8 -*-
"""2026-06 异常排查：① PDF 页数 vs 相邻期 ② 该期逐页产出行数（找 0 行页）③ 结论。
用法：python probe_2026_06.py
"""
import csv, os, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
import pymupdf as fitz
BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
WS = r"D:\dsh\计价软件"
CSV = os.path.join(WS, "out", "信息价", "csv")
BL = os.path.join(WS, "out", "信息价", "ocr2021_blocks")

print("== 各期 PDF 页数（2025-11 ~ 2026-09）==")
rows = []
for n in sorted(os.listdir(BASE)):
    if not n.startswith("202"): continue
    d = os.path.join(BASE, n)
    if not os.path.isdir(d): continue
    pdfs = [f for f in os.listdir(d) if f.lower().endswith(".pdf")]
    if not pdfs: continue
    try:
        doc = fitz.open(os.path.join(d, pdfs[0]))
        rows.append((n[:10], n, doc.page_count))
        doc.close()
    except Exception as e:
        rows.append((n[:10], n, "ERR %s" % e))
for r in rows[-12:]:
    print("  %s  %-46s pages=%s" % (r[0], r[1][:46], r[2]))

print("\n== 2026-06 CSV 行数与逐页 ==")
csvp = None
for f in os.listdir(CSV):
    if "2026年第6期" in f:
        csvp = os.path.join(CSV, f)
print("csv:", csvp)
if csvp:
    rr = list(csv.DictReader(open(csvp, encoding="utf-8-sig")))
    per = Counter(int(x["页码"]) for x in rr)
    print("行数 %d，有行页 %d，最大页 %d" % (len(rr), len(per), max(per)))
    zero = [p for p in range(1, max(per) + 1) if per.get(p, 0) == 0]
    print("0 行页数 %d：%s" % (len(zero), zero[:40]))
    low = sorted(per.items(), key=lambda kv: kv[1])[:10]
    print("行数最少的页：", low)
