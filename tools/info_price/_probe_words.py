# -*- coding: utf-8 -*-
"""看 2021-06 第39页 OCR 词，找价格框，确定旋转与缩放。"""
import json, sys
sys.stdout.reconfigure(encoding="utf-8")
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\upright_202106.jsonl"
for page in (39, 40):
    ws = []
    with open(BLK, encoding="utf-8") as fh:
        for line in fh:
            d = json.loads(line)
            if d["page"] == page:
                ws.append(d)
    print("=== page %d 词 %d ===" % (page, len(ws)))
    for d in ws[:8]:
        print("   x[%.0f,%.0f] y[%.0f,%.0f] %r" % (d["x0"], d["x1"], d["y0"], d["y1"], d["text"]))
    digs = [d for d in ws if d["text"].replace(".", "").isdigit() and len(d["text"].replace(".", "")) >= 4]
    print("   纯数字词 %d 个，前 12：" % len(digs))
    for d in digs[:12]:
        print("      x[%.0f,%.0f] y[%.0f,%.0f] %r" % (d["x0"], d["x1"], d["y0"], d["y1"], d["text"]))
