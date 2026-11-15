# -*- coding: utf-8 -*-
"""重裁 63 张抽检图：编码块 y 落在行下沿，改为 [y0-95, y0+25] 并放宽裁剪宽度。"""
import os, csv, json, re, glob

OUT = r"D:\dsh\计价软件\out\std2024"
CROP = os.path.join(OUT, '抽检')
BOXDIR = r"D:\dsh\计价软件\standards\ocr2024_boxes"
PDFDIR = r"D:\dsh\计价软件\standards\official\2024"

FILES = {'仿古': 'GBT50855', '园林': 'GBT50858', '轨交': 'GBT50861', '城市轨道交通': 'GBT50861',
         '市政': 'GBT50857', '房屋': 'GBT50854', '构筑物': 'GBT50860', '爆破': 'GBT50862',
         '矿山': 'GBT50859', '通用安装': 'GBT50856'}
pdfs = {}
for p in glob.glob(os.path.join(PDFDIR, '*.pdf')):
    for k, code in FILES.items():
        if code in os.path.basename(p):
            pdfs.setdefault(k, p)

def book_key(name):
    for k in ('城市轨道交通', '通用安装', '构筑物', '仿古', '园林', '市政', '房屋', '爆破', '矿山'):
        if k in name:
            return k
    return None

boxes = {}
for p in glob.glob(os.path.join(BOXDIR, '*.blocks.jsonl')):
    k = book_key(os.path.basename(p))
    if not k:
        continue
    bl = [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]
    boxes[k] = dict(path=p, maxx=max(b['x1'] for b in bl))

try:
    import pymupdf as fitz
except Exception:
    import fitz

rows = list(csv.reader(open(os.path.join(OUT, '抽检_60.csv'), encoding='utf-8-sig')))
hdr, data = rows[0], rows[1:]
made = 0
for r in data:
    book, kind, code, page = r[0], r[1], r[2], int(r[4])
    k = book_key(book) or book
    info = boxes.get(k)
    if not info or k not in pdfs:
        continue
    scale = 595.0 / (info['maxx'] + 20)
    y0 = None
    for l in open(info['path'], encoding='utf-8'):
        b = json.loads(l)
        if b['page'] == page and b['text'].strip() == code:
            y0 = b['y0']
            break
    if y0 is None:
        continue
    doc = fitz.open(pdfs[k])
    if not (1 <= page <= doc.page_count):
        doc.close(); continue
    pg = doc[page - 1]
    top = max(0, (y0 - 95) * scale)
    bottom = min(pg.rect.height, (y0 + 25) * scale)
    clip = fitz.Rect(90, top, pg.rect.width - 10, bottom)
    pix = pg.get_pixmap(dpi=200, clip=clip)
    fn = '%s_%s_%s_p%03d.png' % (k, 'U' if kind == '单位' else 'R', code, page)
    pix.save(os.path.join(CROP, fn))
    doc.close()
    r[8] = fn
    made += 1
with open(os.path.join(OUT, '抽检_60.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(hdr); w.writerows(data)
print('重裁 %d 张' % made)
