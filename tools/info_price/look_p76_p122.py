# -*- coding: utf-8 -*-
"""看 2021-06 p76 / p122 页面版式：是全省价表，还是分县市表（多县区列）。"""
import os, sys
import pymupdf
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
PDF_DIR = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\_l3check"
os.makedirs(OUT, exist_ok=True)
pdf = [f for f in os.listdir(PDF_DIR) if f.lower().endswith(".pdf")][0]
doc = pymupdf.open(os.path.join(PDF_DIR, pdf))
for p in (76, 122, 123):
    page = doc[p - 1]
    pm = page.get_pixmap(dpi=150)
    full = os.path.join(OUT, f"p{p}_full.png")
    pm.save(full)
    im = Image.open(full)
    w, h = im.size
    im.crop((0, 0, w, int(h * 0.45))).save(os.path.join(OUT, f"p{p}_top.png"))
    print(f"p{p}: {w}x{h} → top 45% 已存")
doc.close()
