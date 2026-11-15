# -*- coding: utf-8 -*-
"""2024 试点裁图 v2：A 单位组（150 条，每张 20）、B 规则组（60 条子样本，每张 10）。
行带=上/下相邻编码为界（编码在行顶），上下留 20% 余量；标签写明 OCR 值。
"""
import os, csv, json, glob, statistics
from collections import defaultdict

OUT = r"D:\dsh\计价软件\out\std2024"
PILOT = os.path.join(OUT, '试点150')
BOX = r"D:\dsh\计价软件\standards\ocr2024_boxes"
PDF = r"D:\dsh\计价软件\standards\official\2024"
BOOKS = {'房屋': 'GBT50854', '通用安装': 'GBT50856', '市政': 'GBT50857'}
PDFS = {}
for p in glob.glob(os.path.join(PDF, '*.pdf')):
    for k, c in BOOKS.items():
        if c in os.path.basename(p):
            PDFS[k] = p


def book_key(n):
    for k in ('通用安装', '房屋', '市政'):
        if k in n:
            return k
    return None


BL, MAXX = {}, {}
for p in glob.glob(os.path.join(BOX, '*.blocks.jsonl')):
    k = book_key(os.path.basename(p))
    if not k:
        continue
    BL[k] = [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]
    MAXX[k] = max(b['x1'] for b in BL[k])

rows = list(csv.DictReader(open(os.path.join(PILOT, '试样本清单.csv'), encoding='utf-8-sig')))
A = rows
B = [r for r in rows if r['册'] == '房屋'][:20] + [r for r in rows if r['册'] == '通用安装'][:20] + [r for r in rows if r['册'] == '市政'][:20]
print('A %d 条，B %d 条' % (len(A), len(B)))

try:
    import pymupdf as fitz
except Exception:
    import fitz
from PIL import Image, ImageDraw

_cache = {}


def page_ys(k, page):
    key = (k, page)
    if key in _cache:
        return _cache[key]
    ys = sorted(b['y0'] for b in BL[k] if b['page'] == page and b['text'].strip().isdigit()
                and len(b['text'].strip()) == 9)
    _cache[key] = ys
    return ys


def find_code(k, page, code):
    cand = [b for b in BL[k] if b['page'] == page and (b['text'].strip() == code or code in b['text'])]
    if not cand:
        return None
    xs = sorted((b['x0'] + b['x1']) / 2 for b in BL[k] if b['page'] == page)
    cut = xs[int(len(xs) * 0.4)]
    left = [b for b in cand if (b['x0'] + b['x1']) / 2 <= cut]
    return (left or cand)[0]


def crop(k, page, code, tag, dpi=220):
    b = find_code(k, page, code)
    if b is None or k not in PDFS:
        return None, None
    ys = page_ys(k, page)
    cy = (b['y0'] + b['y1']) / 2.0
    prev_y = max([y for y in ys if y < cy - 1], default=None)
    next_y = min([y for y in ys if y > cy + 1], default=None)
    rtop = prev_y if prev_y is not None else cy - 70
    rbot = next_y if next_y is not None else cy + 70
    pad = 0.2 * (rbot - rtop)
    doc = fitz.open(PDFS[k])
    pg = doc[page - 1]
    scale = 595.0 / (MAXX[k] + 20.0)
    top = max(0.0, (rtop - pad) * scale)
    bot = min(pg.rect.height, (rbot + 1.2 * pad) * scale)
    pix = pg.get_pixmap(dpi=dpi, clip=fitz.Rect(150 * scale, top, pg.rect.width - 4, bot))
    doc.close()
    im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    d = ImageDraw.Draw(im)
    rt = ((rtop) * scale - top) * dpi / 72.0
    rb = ((rbot) * scale - top) * dpi / 72.0
    d.rectangle([0, max(0, rt), im.width - 1, min(im.height - 1, rb)], outline=(210, 0, 0), width=3)
    fn = os.path.join(PILOT, '_v2_%s_%s_p%03d.png' % (tag, code, page))
    im.save(fn)
    return fn, dict(rtop=rtop, rbot=rbot, cy=cy)


def montage(items, tag, per, lane):
    W = 1600
    LB = 58
    made = []
    for gi in range(0, len(items), per):
        g = items[gi:gi + per]
        parts = []
        for s in g:
            fn, info = crop(s['册'], int(s['页']), s['编码'], tag)
            if not fn:
                continue
            im = Image.open(fn).convert('RGB')
            r = W / im.width
            im2 = im.resize((W, max(28, int(im.height * r))), Image.LANCZOS)
            l1 = '%s %s %s p%s   OCR单位=%s' % (s['册'], s['编码'], s['名称'][:16], s['页'], s['OCR单位'] or '空')
            l2 = 'OCR规则: %s' % ((s['OCR规则'] or '空')[:52])
            parts.append(((l1, l2), im2))
        if not parts:
            continue
        H = sum(im.height + LB for _, im in parts)
        cv = Image.new('RGB', (W, H), 'white')
        dd = ImageDraw.Draw(cv)
        y = 0
        for (l1, l2), im in parts:
            dd.rectangle([0, y, W, y + LB], fill=(236, 236, 236))
            dd.text((8, y + 8), l1, fill=(0, 0, 0))
            dd.text((8, y + 32), l2[:180], fill=(20, 20, 130))
            y += LB
            cv.paste(im, (0, y))
            y += im.height
        out = os.path.join(PILOT, '_m_%s_%02d.png' % (tag, gi // per + 1))
        cv.save(out)
        made.append(out)
    return made


ma = montage(A, 'A', 20, 'unit')
mb = montage(B, 'B', 10, 'rule')
print('A montage %d 张: %s' % (len(ma), [os.path.basename(x) for x in ma]))
print('B montage %d 张: %s' % (len(mb), [os.path.basename(x) for x in mb]))
