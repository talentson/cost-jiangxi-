# -*- coding: utf-8 -*-
"""校准验证：OCR 坐标若来自 2000x2800 的 A4 页面图，则 scale=595/2000=0.2975。
用 房建 p14 010101001 与 仿古 p14 020101001 两行验证。"""
import json, os
try:
    import pymupdf as fitz
except Exception:
    import fitz
from PIL import Image, ImageDraw

OUT = r"D:\dsh\计价软件\out\std2024\试点150"
CASES = [
    ('房建', r"D:\dsh\计价软件\standards\ocr2024_boxes\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.blocks.jsonl",
     r"D:\dsh\计价软件\standards\official\2024\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.pdf", 14, '010101001'),
    ('仿古', r"D:\dsh\计价软件\standards\ocr2024_boxes\仿古建筑工程工程量计算标准-GBT50855-2024.blocks.jsonl",
     r"D:\dsh\计价软件\standards\official\2024\仿古建筑工程工程量计算标准-GBT50855-2024.pdf", 14, '020101001'),
]
SCALE = 595.0 / 2000.0
for name, box, pdf, page, code in CASES:
    bl = [json.loads(l) for l in open(box, encoding='utf-8') if l.strip()]
    b = [x for x in bl if x['page'] == page and x['text'].strip() == code][0]
    ys = sorted(x['y0'] for x in bl if x['page'] == page and x['text'].strip().isdigit() and len(x['text'].strip()) == 9)
    cy = (b['y0'] + b['y1']) / 2
    prev = max([y for y in ys if y < cy - 1], default=cy - 60)
    nxt = min([y for y in ys if y > cy + 1], default=cy + 60)
    doc = fitz.open(pdf)
    pg = doc[page - 1]
    top = max(0, (prev - 6) * SCALE)
    bot = min(pg.rect.height, (nxt + 6) * SCALE)
    pix = pg.get_pixmap(dpi=220, clip=fitz.Rect(20, top, pg.rect.width - 4, bot))
    doc.close()
    im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    d = ImageDraw.Draw(im)
    rt = (prev * SCALE - top) * 220 / 72.0
    rb = (nxt * SCALE - top) * 220 / 72.0
    d.rectangle([0, max(0, rt), im.width - 1, min(im.height - 1, rb)], outline=(200, 0, 0), width=3)
    fn = os.path.join(OUT, '_cal_%s_%s_p%03d.png' % (name, code, page))
    im.save(fn)
    print(name, code, 'y_ocr', round(b['y0']), '-> y_pdf', round(b['y0'] * SCALE, 1), 'band', round(top, 1), round(bot, 1), fn)
