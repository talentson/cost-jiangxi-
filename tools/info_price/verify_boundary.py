# -*- coding: utf-8 -*-
"""渲染 2021-06 p80–p84 顶部，定位南昌段与九江县区块的边界。"""
import os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
import fitz
from PIL import Image, ImageDraw
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
OUTD = r"D:\dsh\计价软件\out\信息价\_gate\_l3l4"
PDFI = {}
for dp, _, fs in os.walk(ROOT):
    for f in fs:
        if f.lower().endswith(".pdf"):
            PDFI.setdefault(f, os.path.join(dp, f))
con = sqlite3.connect(DB)
src = {(i, int(p)): s for i, p, s in con.execute(
    "select issue,page,src_pdf from info_price where issue='2021-06' group by issue,page")}
con.close()
doc = fitz.open(PDFI[src[("2021-06", 80)]])
tiles = []
for pg in (80, 81, 82, 83, 84):
    page = doc[pg - 1]; r = page.rect
    pix = page.get_pixmap(clip=fitz.Rect(0, r.height * 0.06, r.width, r.height * 0.30),
                          matrix=fitz.Matrix(2.0, 2.0))
    t = os.path.join(OUTD, "b_%d.png" % pg); pix.save(t)
    tiles.append(("2021-06 p%d" % pg, Image.open(t).convert("RGB")))
doc.close()
W = max(t[1].width for t in tiles); LAB = 24
H = sum(t[1].height + LAB for t in tiles)
sheet = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(sheet); y = 0
for label, im in tiles:
    d.text((6, y + 5), label, fill="red"); y += LAB; sheet.paste(im, (0, y)); y += im.height
outp = os.path.join(OUTD, "verify_nc_boundary.png")
sheet.save(outp)
print("->", outp, sheet.size)
