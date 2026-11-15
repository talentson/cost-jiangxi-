# -*- coding: utf-8 -*-
"""三页版式核对：p58 / p104 / p123（单位覆盖率 7%–40%，疑分市表/竖版表结构）。
渲染 200dpi 整页缩图，供目视判列序。"""
import os, sys
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
import fitz

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\_layout3"
os.makedirs(OUT, exist_ok=True)
con = sqlite3.connect(DB)
src = con.execute("select distinct src_pdf from info_price where issue='2021-06'").fetchone()[0]
con.close()
path = None
for dp, _, fs in os.walk(ROOT):
    if src in fs:
        path = os.path.join(dp, src); break
doc = fitz.open(path)
for p in (58, 104, 123):
    pg = doc[p - 1]
    pix = pg.get_pixmap(matrix=fitz.Matrix(200 / 72.0, 200 / 72.0))
    fp = os.path.join(OUT, "p%03d.png" % p)
    pix.save(fp)
    print("p%-4s rect=%s rotation=%s -> %s (%dx%d)" % (p, pg.rect, pg.rotation, fp, pix.width, pix.height))
doc.close()
