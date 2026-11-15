# -*- coding: utf-8 -*-
"""回图 5 个分节头页：核 OCR 标题与图像是否一致（只读）。"""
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
    "select issue,page,src_pdf from info_price group by issue,page")}
con.close()

PAGES = [("2021-04", 55), ("2021-06", 122), ("2021-04", 141), ("2021-12", 147), ("2021-05", 83)]
tiles = []
for iss, pg in PAGES:
    doc = fitz.open(PDFI[src[(iss, pg)]]); page = doc[pg - 1]
    r = page.rect
    clip = fitz.Rect(0, r.height * 0.10, r.width, r.height * 0.28)
    pix = page.get_pixmap(clip=clip, matrix=fitz.Matrix(2.8, 2.8))
    tmp = os.path.join(OUTD, "t_%s_p%d.png" % (iss.replace("-", ""), pg))
    pix.save(tmp); doc.close()
    tiles.append(("%s p%d" % (iss, pg), Image.open(tmp).convert("RGB")))

W = max(t[1].width for t in tiles)
LAB = 26
H = sum(t[1].height + LAB for t in tiles)
sheet = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(sheet)
y = 0
for label, im in tiles:
    d.text((6, y + 6), label, fill="red")
    y += LAB; sheet.paste(im, (0, y)); y += im.height
outp = os.path.join(OUTD, "verify5_titles.png")
sheet.save(outp)
print("->", outp, sheet.size)
