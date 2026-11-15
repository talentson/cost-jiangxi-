# -*- coding: utf-8 -*-
"""检查 2021 各期 PDF 页面尺寸（判断 200dpi 渲染图是否过大导致 OCR 慢）。"""
import glob
import os
import sys

import pymupdf

sys.stdout.reconfigure(encoding="utf-8")
BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
pdfs = []
for d in sorted(glob.glob(os.path.join(BASE, "2021-*"))):
    if os.path.isdir(d):
        f = glob.glob(os.path.join(d, "*.pdf"))
        if f:
            pdfs.append(f[0])
for p in pdfs:
    doc = pymupdf.open(p)
    sizes = []
    for i in range(min(4, len(doc))):
        r = doc[i].rect
        sizes.append((round(r.width), round(r.height), round(r.width * 200 / 72), round(r.height * 200 / 72)))
    print(os.path.basename(p)[:40], "pages", len(doc), "| pt/pixels@200dpi", sizes[:3])
    doc.close()
