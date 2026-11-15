# -*- coding: utf-8 -*-
"""探 2021 PDF 页面旋向与 OCR 坐标空间是否一致。"""
import json, os, sys
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import fitz

PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\upright_202106.jsonl"
doc = fitz.open(PDF)
print("页数", doc.page_count)
for pno in (38, 39, 59, 61):
    pg = doc[pno]
    print("page index %d: rect=%s rotation=%s" % (pno, pg.rect, pg.rotation))
mx = my = 0
n = 0
with open(BLK, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        if d["page"] == 39:
            mx = max(mx, d["x1"]); my = max(my, d["y1"]); n += 1
print("OCR page39 词数 %d, 坐标范围 max x=%.0f max y=%.0f" % (n, mx, my))
doc.close()
