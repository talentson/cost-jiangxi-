# -*- coding: utf-8 -*-
"""2024 三册试点 v4：
  U 组：150 条单位格（只裁本行 计量单位 单元格，25 条/张 × 6 张）——判「印刷单位 vs OCR 单位」
  R 组：30 条规则格（房建/安装/市政各 10 条，只裁本行 规则 单元格，10 条/张 × 3 张）——判「完整/片段/错」
单位列/规则列位置按当页表头块取；本行行界=上/下相邻编码块 y。
"""
import os, csv, json, glob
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

try:
    import pymupdf as fitz
except Exception:
    import fitz
from PIL import Image, ImageDraw

HDR = {'项目编码': 'code', '项目名称': 'name', '项目特征': 'feat', '计量单位': 'unit',
       '工程量计算规则': 'rule', '工作内容': 'work'}
_b = {}


def cols_of(k, page):
    key = (k, page)
    if key in _b:
        return _b[key]
    cand = []
    for b in BL[k]:
        if b['page'] != page:
            continue
        t = b['text'].replace(' ', '')
        if not t or len(t) > 10 or (b['x1'] - b['x0']) > 220:
            continue
        hits = [v for kk, v in HDR.items() if kk in t]
        if len(hits) == 1:
            cand.append((b, hits[0]))
    cols = {}
    if cand:
        ymin = min(b['y0'] for b, _ in cand)
        for b, v in cand:
            if b['y0'] <= ymin + 20:
                cols.setdefault(v, (b['x0'] + b['x1']) / 2)
    _b[key] = cols
    return cols


def ys_of(k, page):
    return sorted(b['y0'] for b in BL[k] if b['page'] == page and b['text'].strip().isdigit()
                  and len(b['text'].strip()) == 9)


def find_code(k, page, code):
    cand = [b for b in BL[k] if b['page'] == page and (b['text'].strip() == code or code in b['text'])]
    if not cand:
        return None
    xs = sorted((b['x0'] + b['x1']) / 2 for b in BL[k] if b['page'] == page)
    cut = xs[int(len(xs) * 0.4)]
    left = [b for b in cand if (b['x0'] + b['x1']) / 2 <= cut]
    return (left or cand)[0]


def rowband(k, page, b):
    ys = ys_of(k, page)
    cy = (b['y0'] + b['y1']) / 2.0
    prev_y = max([y for y in ys if y < cy - 1], default=None)
    next_y = min([y for y in ys if y > cy + 1], default=None)
    rtop = prev_y if prev_y is not None else cy - 55
    rbot = next_y if next_y is not None else cy + 55
    return rtop, rbot


def crop(k, page, code, mode, dpi=300):
    b = find_code(k, page, code)
    if b is None or k not in PDFS:
        return None
    cols = cols_of(k, page)
    rtop, rbot = rowband(k, page, b)
    pad = 0.06 * (rbot - rtop)
    if mode == 'U':
        uc = cols.get('unit', MAXX[k] * 0.55)
        x0, x1 = uc - 150, uc + 170
    else:
        rc = cols.get('rule', MAXX[k] * 0.7)
        x0, x1 = rc - 120, MAXX[k] + 40
    doc = fitz.open(PDFS[k])
    pg = doc[page - 1]
    scale = 595.0 / (MAXX[k] + 20.0)
    clip = fitz.Rect(x0 * scale, max(0, (rtop - pad) * scale),
                     min(pg.rect.width - 2, x1 * scale), min(pg.rect.height, (rbot + pad) * scale))
    pix = pg.get_pixmap(dpi=dpi, clip=clip)
    doc.close()
    im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    d = ImageDraw.Draw(im)
    rt = (rtop * scale - clip.y0) * dpi / 72.0
    rb = (rbot * scale - clip.y0) * dpi / 72.0
    d.rectangle([0, max(0, rt), im.width - 1, min(im.height - 1, rb)], outline=(200, 0, 0), width=2)
    fn = os.path.join(PILOT, '_v4_%s_%s_%s_p%03d.png' % (mode, k, code, page))
    im.save(fn)
    return fn


def montage(items, mode, per, W, LB=26):
    out = []
    for gi in range(0, len(items), per):
        g = items[gi:gi + per]
        parts = []
        for s in g:
            fn = crop(s['册'], int(s['页']), s['编码'], mode)
            if not fn:
                continue
            im = Image.open(fn).convert('RGB')
            r = W / im.width
            im2 = im.resize((W, max(20, int(im.height * r))), Image.LANCZOS)
            lab = '%s %s %s p%s | OCR单位=%s' % (s['册'], s['编码'], s['名称'][:12], s['页'], s['OCR单位'] or '空')
            if mode == 'R':
                lab = '%s %s p%s | OCR规则=%s' % (s['册'], s['编码'], s['页'], (s['OCR规则'] or '空')[:60])
            parts.append((lab, im2))
        if not parts:
            continue
        H = sum(im.height + LB for _, im in parts)
        cv = Image.new('RGB', (W, H), 'white')
        dd = ImageDraw.Draw(cv)
        y = 0
        for lab, im in parts:
            dd.rectangle([0, y, W, y + LB], fill=(238, 238, 238))
            dd.text((5, y + 5), lab[:160], fill=(0, 0, 0))
            y += LB
            cv.paste(im, (0, y))
            y += im.height
        f = os.path.join(PILOT, '_m_%s_%02d.png' % (mode, gi // per + 1))
        cv.save(f)
        out.append(f)
    return out


rows = list(csv.DictReader(open(os.path.join(PILOT, '试样本清单.csv'), encoding='utf-8-sig')))
R = [(r, i) for i, r in enumerate(rows) if i % 5 == 0][:30]   # 每 5 条取 1，跨三册均匀
R = [r for r, _ in R]
mu = montage(rows, 'U', 25, 620)
mr = montage(R, 'R', 10, 1400)
print('U %s' % [os.path.basename(x) for x in mu])
print('R %s（%d 条）' % ([os.path.basename(x) for x in mr], len(R)))
