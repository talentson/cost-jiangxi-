# -*- coding: utf-8 -*-
"""分轴/固定比例 0.36 的三页验证：房建 p14 010101001、仿古 p14 020101001、市政 p12 040101001。"""
import json, os
try:
    import pymupdf as fitz
except Exception:
    import fitz
from PIL import Image, ImageDraw

OUT = r"D:\dsh\计价软件\out\std2024\试点150"
BOX = r"D:\dsh\计价软件\standards\ocr2024_boxes"
PDFD = r"D:\dsh\计价软件\standards\official\2024"
S = 0.36
CASES = [
    ('房建', '房屋建筑与装饰工程工程量计算标准-GBT50854-2024', 14, '010101001'),
    ('仿古', '仿古建筑工程工程量计算标准-GBT50855-2024', 14, '020101001'),
    ('市政', '市政工程工程量计算标准-GBT50857-2024', 12, '040101001'),
]
parts = []
for name, stem, page, code in CASES:
    bl = [json.loads(l) for l in open(os.path.join(BOX, stem + '.blocks.jsonl'), encoding='utf-8') if l.strip()]
    c = [x for x in bl if x['page'] == page and x['text'].strip() == code]
    if not c:
        print('缺块', name, code)
        continue
    b = c[0]
    ys = sorted(x['y0'] for x in bl if x['page'] == page and x['text'].strip().isdigit() and len(x['text'].strip()) == 9)
    cy = (b['y0'] + b['y1']) / 2
    prev = max([y for y in ys if y < cy - 1], default=cy - 55)
    nxt = min([y for y in ys if y > cy + 1], default=cy + 55)
    doc = fitz.open(os.path.join(PDFD, stem + '.pdf'))
    pg = doc[page - 1]
    top = max(0, (prev - 4) * S)
    bot = min(pg.rect.height, (nxt + 4) * S)
    pix = pg.get_pixmap(dpi=200, clip=fitz.Rect(20, top, pg.rect.width - 4, bot))
    doc.close()
    im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, im.width - 1, im.height - 1], outline=(200, 0, 0), width=3)
    parts.append(('%s %s p%s  期望行=%s' % (name, code, page, code), im))
    print(name, code, 'band', round(top, 1), round(bot, 1))

W = 1500
LB = 32
ims = []
for lab, im in parts:
    r = W / im.width
    ims.append((lab, im.resize((W, max(30, int(im.height * r))), Image.LANCZOS)))
H = sum(im.height + LB for _, im in ims)
cv = Image.new('RGB', (W, H), 'white')
d = ImageDraw.Draw(cv)
y = 0
for lab, im in ims:
    d.rectangle([0, y, W, y + LB], fill=(240, 240, 240))
    d.text((8, y + 8), lab, fill=(180, 0, 0))
    y += LB
    cv.paste(im, (0, y))
    y += im.height
cv.save(os.path.join(OUT, '_calib3pages.png'))
print('saved')
