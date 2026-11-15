# -*- coding: utf-8 -*-
"""校准裁决：同一行（房建 p14 010101001）用 3 个候选 y 比例裁出并排图，一次读图定标。"""
import json, os
try:
    import pymupdf as fitz
except Exception:
    import fitz
from PIL import Image, ImageDraw

OUT = r"D:\dsh\计价软件\out\std2024\试点150"
BOX = r"D:\dsh\计价软件\standards\ocr2024_boxes\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.blocks.jsonl"
PDF = r"D:\dsh\计价软件\standards\official\2024\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.pdf"
PAGE = 14
CODE = '010101001'
bl = [json.loads(l) for l in open(BOX, encoding='utf-8') if l.strip()]
b = [x for x in bl if x['page'] == PAGE and x['text'].strip() == CODE][0]
ys = sorted(x['y0'] for x in bl if x['page'] == PAGE and x['text'].strip().isdigit() and len(x['text'].strip()) == 9)
cy = (b['y0'] + b['y1']) / 2
prev = max([y for y in ys if y < cy - 1], default=cy - 55)
nxt = min([y for y in ys if y > cy + 1], default=cy + 55)
print('code y', b['y0'], 'prev', prev, 'next', nxt)

doc = fitz.open(PDF)
pg = doc[PAGE - 1]
parts = []
for S in (0.30, 0.36, 0.392):
    top = max(0, (prev - 4) * S)
    bot = min(pg.rect.height, (nxt + 4) * S)
    pix = pg.get_pixmap(dpi=200, clip=fitz.Rect(20, top, pg.rect.width - 4, bot))
    im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    parts.append((S, top, bot, im))
doc.close()

W = 1500
LB = 34
ims = []
for S, top, bot, im in parts:
    r = W / im.width
    im2 = im.resize((W, max(30, int(im.height * r))), Image.LANCZOS)
    ims.append(('scale=%.3f  clip %.1f-%.1f pt' % (S, top, bot), im2))
H = sum(im.height + LB for _, im in ims)
cv = Image.new('RGB', (W, H), 'white')
d = ImageDraw.Draw(cv)
y = 0
for lab, im in ims:
    d.rectangle([0, y, W, y + LB], fill=(240, 240, 240))
    d.text((8, y + 10), lab + '   ← 应出现 010101001 挖单独土方', fill=(180, 0, 0))
    y += LB
    cv.paste(im, (0, y))
    y += im.height
fn = os.path.join(OUT, '_calib3.png')
cv.save(fn)
print(fn, cv.width, cv.height)
