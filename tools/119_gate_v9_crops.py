# -*- coding: utf-8 -*-
"""门禁 v9：用校准后的 200dpi 像素比例 0.36 重裁 83 条样本（63 门禁 + 20 严格），出 montage。

关键修正（2026-11-09 实测）：OCR 块坐标是 200dpi 像素空间，y_pdf = y_ocr * 72/200 = 0.36*y。
之前用 595/(MAXX+20)≈0.39 导致行带整体下移 1–3 行，裁图对错行。
行带 = [上一条编码 y, 下一条编码 y]（编码在行顶），上下留 6 像素余量。
"""
import os, csv, json, glob, statistics
from collections import defaultdict

OUT = r"D:\dsh\计价软件\out\std2024"
CTX = os.path.join(OUT, '抽检_v9')
BOX = r"D:\dsh\计价软件\standards\ocr2024_boxes"
PDFD = r"D:\dsh\计价软件\standards\official\2024"
S = 0.36
os.makedirs(CTX, exist_ok=True)
FILES = {'仿古': 'GBT50855', '园林': 'GBT50858', '城市轨道交通': 'GBT50861', '市政': 'GBT50857',
         '房屋': 'GBT50854', '构筑物': 'GBT50860', '爆破': 'GBT50862', '矿山': 'GBT50859',
         '通用安装': 'GBT50856'}
PDF = {}
for p in glob.glob(os.path.join(PDFD, '*.pdf')):
    for k, c in FILES.items():
        if c in os.path.basename(p):
            PDF.setdefault(k, p)


def book_key(n):
    for k in ('城市轨道交通', '通用安装', '构筑物', '仿古', '园林', '市政', '房屋', '爆破', '矿山'):
        if k in n:
            return k
    return None


BL = {}
for p in glob.glob(os.path.join(BOX, '*.blocks.jsonl')):
    k = book_key(os.path.basename(p))
    if k:
        BL[k] = [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]

try:
    import pymupdf as fitz
except Exception:
    import fitz
from PIL import Image, ImageDraw

CACHE = {}


def ys_of(k, page):
    key = (k, page)
    if key not in CACHE:
        CACHE[key] = sorted(b['y0'] for b in BL[k] if b['page'] == page and b['text'].strip().isdigit()
                            and len(b['text'].strip()) == 9)
    return CACHE[key]


def find_code(k, page, code):
    cand = [b for b in BL[k] if b['page'] == page and (b['text'].strip() == code or code in b['text'])]
    if not cand:
        return None
    xs = sorted((b['x0'] + b['x1']) / 2 for b in BL[k] if b['page'] == page)
    cut = xs[int(len(xs) * 0.4)]
    left = [b for b in cand if (b['x0'] + b['x1']) / 2 <= cut]
    return (left or cand)[0]


def crop(k, page, code):
    b = find_code(k, page, code)
    if b is None or k not in PDF:
        return None
    ys = ys_of(k, page)
    cy = (b['y0'] + b['y1']) / 2
    prev = max([y for y in ys if y < cy - 1], default=cy - 55)
    nxt = min([y for y in ys if y > cy + 1], default=cy + 55)
    doc = fitz.open(PDF[k])
    if not (1 <= page <= doc.page_count):
        doc.close(); return None
    pg = doc[page - 1]
    top = max(0, (prev - 6) * S)
    bot = min(pg.rect.height, (nxt + 6) * S)
    pix = pg.get_pixmap(dpi=200, clip=fitz.Rect(16, top, pg.rect.width - 4, bot))
    doc.close()
    im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    d = ImageDraw.Draw(im)
    rt = (prev * S - top) * 200 / 72.0
    rb = (nxt * S - top) * 200 / 72.0
    d.rectangle([0, max(0, rt), im.width - 1, min(im.height - 1, rb)], outline=(200, 0, 0), width=3)
    fn = os.path.join(CTX, '_c_%s_%s_p%03d.png' % (k, code, page))
    im.save(fn)
    return fn


rows = list(csv.DictReader(open(os.path.join(OUT, '抽检_v8', '样本表.csv'), encoding='utf-8-sig')))
ok = []
for r in rows:
    k = book_key(r['册']) or r['册']
    fn = crop(k, int(r['页']), r['编码'])
    if fn:
        ok.append((r, fn))
print('裁图 %d/%d' % (len(ok), len(rows)))

W = 1500
LB = 30
for gi in range(0, len(ok), 6):
    g = ok[gi:gi + 6]
    parts = []
    for r, fn in g:
        im = Image.open(fn).convert('RGB')
        rt = W / im.width
        im2 = im.resize((W, max(30, int(im.height * rt))), Image.LANCZOS)
        lab = '%s|%s|%s|%s|p%s' % (r['册'], r['类别'], r['编码'], r['名称'][:10], r['页'])
        parts.append((lab, im2))
    H = sum(im.height + LB for _, im in parts)
    cv = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(cv)
    y = 0
    for lab, im in parts:
        d.rectangle([0, y, W, y + LB], fill=(235, 235, 235))
        d.text((6, y + 8), lab, fill=(0, 0, 0))
        y += LB
        cv.paste(im, (0, y))
        y += im.height
    cv.save(os.path.join(CTX, '_montage_%02d.png' % (gi // 6 + 1)))
print('montage %d 张' % ((len(ok) + 5) // 6))
