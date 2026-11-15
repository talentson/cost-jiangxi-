# -*- coding: utf-8 -*-
"""回图 5 页：把 L4 页顶部（y<22%）渲染成一张对照图，供人工比对页眉/标题是否带城市名。"""
import os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
import fitz
from PIL import Image, ImageDraw

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUTD = os.path.join(GATE, "_l3l4")
os.makedirs(OUTD, exist_ok=True)

PDFI = {}
for dp, _, fs in os.walk(ROOT):
    for f in fs:
        if f.lower().endswith(".pdf"):
            PDFI.setdefault(f, os.path.join(dp, f))
con = sqlite3.connect(DB)
src = {(i, int(p)): s for i, p, s in con.execute(
    "select issue,page,src_pdf from info_price group by issue,page")}
con.close()

PAGES = [("2021-04", 28), ("2021-05", 104), ("2021-07", 95), ("2021-10", 105), ("2021-12", 137)]
tiles = []
for iss, pg in PAGES:
    pdf = PDFI[src[(iss, pg)]]
    doc = fitz.open(pdf); page = doc[pg - 1]
    r = page.rect
    clip = fitz.Rect(0, 0, r.width, r.height * 0.22)
    pix = page.get_pixmap(clip=clip, matrix=fitz.Matrix(2.6, 2.6))
    p = os.path.join(OUTD, "hdr_%s_p%d.png" % (iss.replace("-", ""), pg))
    pix.save(p)
    doc.close()
    im = Image.open(p).convert("RGB")
    tiles.append((("%s p%d" % (iss, pg)), im))

W = max(t[1].width for t in tiles)
LAB = 26
H = sum(t[1].height + LAB for t in tiles)
sheet = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(sheet)
y = 0
for label, im in tiles:
    d.text((6, y + 6), label, fill="red")
    y += LAB
    sheet.paste(im, (0, y))
    y += im.height
outp = os.path.join(OUTD, "verify5_headers.png")
sheet.save(outp)
print("->", outp, sheet.size)
