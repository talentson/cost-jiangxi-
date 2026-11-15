# -*- coding: utf-8 -*-
"""横版页转正 + 裁行带：2021-10 p110 中钢板(T) 行。"""
import os, sys
import pymupdf
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
PDF_DIR = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-10-31_江西省材料价格参考信息2021年第10期"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\_ucheck85"
pdf = [f for f in os.listdir(PDF_DIR) if f.lower().endswith(".pdf")][0]
doc = pymupdf.open(os.path.join(PDF_DIR, pdf))
page = doc[109]
print("rotation:", page.rotation, "rect:", page.rect)

tmp = os.path.join(OUT, "p110_raw.png")
page.get_pixmap(dpi=200).save(tmp)
im = Image.open(tmp)
print("raw size:", im.size)
for ang, tag in ((90, "ccw"), (-90, "cw")):
    r = im.rotate(ang, expand=True)
    p = os.path.join(OUT, f"p110_{tag}.png")
    r.save(p)
    print("saved", p, r.size)
doc.close()

