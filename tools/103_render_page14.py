# -*- coding: utf-8 -*-
"""渲染 PDF 第 14 页整页，确认第一行编码是不是 010101001（排查行偏移）。"""
import os
try:
    import pymupdf as fitz
except Exception:
    import fitz

PDF = r"D:\dsh\计价软件\standards\official\2024\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.pdf"
OUT = r"D:\dsh\计价软件\out\std2024\试点150"
doc = fitz.open(PDF)
print('页数', doc.page_count)
pg = doc[13]
pix = pg.get_pixmap(dpi=150)
pix.save(os.path.join(OUT, '_page14_full.png'))
print('size', pix.width, pix.height, 'page rect', pg.rect)
doc.close()
