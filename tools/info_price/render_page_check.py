# -*- coding: utf-8 -*-
"""渲染 2021-06 某页（默认 p51）上半页裁图，用于核对单位列是否真的空白。"""
import os
import sys

import pymupdf

sys.stdout.reconfigure(encoding="utf-8")
PDF_DIR = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期"
OUT_DIR = r"D:\dsh\计价软件\out\信息价\_gate\_pagecheck"
page_no = int(sys.argv[1]) if len(sys.argv) > 1 else 51

pdf = [f for f in os.listdir(PDF_DIR) if f.lower().endswith(".pdf")][0]
doc = pymupdf.open(os.path.join(PDF_DIR, pdf))
page = doc[page_no - 1]
r = page.rect
clip = pymupdf.Rect(r.x0, r.y0 + r.height * 0.10, r.x1, r.y0 + r.height * 0.55)
os.makedirs(OUT_DIR, exist_ok=True)
out = os.path.join(OUT_DIR, f"p{page_no}_top.png")
page.get_pixmap(dpi=170, clip=clip).save(out)
print("saved", out, "size", os.path.getsize(out))
doc.close()
