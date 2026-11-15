# -*- coding: utf-8 -*-
"""在一期 OCR jsonl 里定位某价格串，看页号与坐标范围，确定 DB page ↔ jsonl page 的对应。"""
import json, sys
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\upright_202106.jsonl"
want = "6630"
pages = defaultdict(lambda: [0, 0, 0, 0, 0])  # n, maxx, maxy, minx, miny
hits = []
with open(BLK, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        p = pages[d["page"]]
        p[0] += 1; p[1] = max(p[1], d["x1"]); p[2] = max(p[2], d["y1"])
        p[3] = min(p[3], d["x0"]) if p[0] > 1 else d["x0"]
        p[4] = min(p[4], d["y0"]) if p[0] > 1 else d["y0"]
        if want in d["text"]:
            hits.append((d["page"], round(d["x0"]), round(d["y0"]), round(d["x1"]), round(d["y1"]), d["text"]))
print("页数 %d；pages keys 样例 %s" % (len(pages), sorted(pages)[:8]))
for pg in sorted(pages)[:4]:
    n, mx, my, mnx, mny = pages[pg]
    print("  jsonl page %-4s 词%4d x[%.0f,%.0f] y[%.0f,%.0f]" % (pg, n, mnx, mx, mny, my))
print("\n含『%s』的框：%d 个" % (want, len(hits)))
for h in hits[:12]:
    print("   page%-4s x[%d,%d] y[%d,%d] %r" % (h[0], h[1], h[3], h[2], h[4], h[5]))
