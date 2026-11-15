# -*- coding: utf-8 -*-
"""用库内 src_pdf 精确渲染 2021-06 p77 上半与中部（核 石屑 序8 所在表）。"""
import os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
import fitz
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
OUTD = r"D:\dsh\计价软件\out\信息价\_gate\_l3l4"
PDFI = {}
for dp, _, fs in os.walk(ROOT):
    for f in fs:
        if f.lower().endswith(".pdf"):
            PDFI.setdefault(f, os.path.join(dp, f))
con = sqlite3.connect(DB)
src = dict(((i, int(p)), s) for i, p, s in con.execute(
    "select issue,page,src_pdf from info_price where issue='2021-06' group by issue,page"))
con.close()
print("src_pdf =", src[(2021 if False else "2021-06", 77)])
doc = fitz.open(PDFI[src[("2021-06", 77)]])
page = doc[76]
r = page.rect
pix = page.get_pixmap(clip=fitz.Rect(0, r.height * 0.06, r.width, r.height * 0.52),
                      matrix=fitz.Matrix(2.2, 2.2))
outp = os.path.join(OUTD, "q77_right.png")
pix.save(outp)
print("->", outp, pix.width, pix.height)
