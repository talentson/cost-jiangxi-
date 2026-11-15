# -*- coding: utf-8 -*-
"""重裁 63 条抽检图（按册行高校准）并拼成 montage；另抽 20 条严格规则修订一并裁。
行高：同页相邻编码块 y 差的中位数。裁 [code_y - 0.9*rowH, code_y + 0.25*rowH]，横向取整页宽。
产出 out\std2024\抽检\_montage_<n>.png
"""
import os, csv, json, glob, statistics
from collections import defaultdict

OUT = r"D:\dsh\计价软件\out\std2024"
CROP = os.path.join(OUT, '抽检')
BOXDIR = r"D:\dsh\计价软件\standards\ocr2024_boxes"
PDFDIR = r"D:\dsh\计价软件\standards\official\2024"
FILES = {'仿古': 'GBT50855', '园林': 'GBT50858', '城市轨道交通': 'GBT50861',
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

blocks_by_book, rowh_by_book = {}, {}
for p in glob.glob(os.path.join(BOXDIR, '*.blocks.jsonl')):
    k = book_key(os.path.basename(p))
    if not k:
        continue
    bl = [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]
    blocks_by_book[k] = bl
    bypage = defaultdict(list)
    for b in bl:
        if b['text'].strip().isdigit() and len(b['text'].strip()) == 9:
            bypage[b['page']].append(b['y0'])
    diffs = []
    for _, ys in bypage.items():
        ys.sort()
        diffs += [round(ys[i+1] - ys[i], 1) for i in range(len(ys) - 1)]
    rowh_by_book[k] = statistics.median(diffs) if diffs else 60.0
print('各册行高中位数:', {k: round(v, 1) for k, v in rowh_by_book.items()})

try:
    import pymupdf as fitz
except Exception:
    import fitz
from PIL import Image, ImageDraw

def crop_one(k, page, code, tag):
    bl = blocks_by_book.get(k)
    if not bl or k not in pdfs:
        return None
    maxx = max(b['x1'] for b in bl)
    scale = 595.0 / (maxx + 20)
    y0 = None
    for b in bl:
        if b['page'] == page and b['text'].strip() == code and len(code) == 9:
            y0 = b['y0']; break
    if y0 is None:
        return None
    rh = rowh_by_book[k]
    doc = fitz.open(pdfs[k])
    if not (1 <= page <= doc.page_count):
        doc.close(); return None
    pg = doc[page - 1]
    top = max(0, (y0 - 0.9 * rh) * scale)
    bot = min(pg.rect.height, (y0 + 0.25 * rh) * scale)
    clip = fitz.Rect(60, top, pg.rect.width - 5, bot)
    pix = pg.get_pixmap(dpi=200, clip=clip)
    doc.close()
    fn = os.path.join(CROP, '_c_%s_%s_%s_p%03d.png' % (k, tag, code, page))
    pix.save(fn)
    return fn

rows = list(csv.reader(open(os.path.join(OUT, '抽检_60.csv'), encoding='utf-8-sig')))
hdr, data = rows[0], rows[1:]
paths = []
for r in data:
    k = book_key(r[0]) or r[0]
    fn = crop_one(k, int(r[4]), r[2], 'U' if r[1] == '单位' else 'R')
    if fn:
        r[8] = os.path.basename(fn)
        paths.append((k, r[1], r[2], fn))
print('裁图 %d/%d' % (len(paths), len(data)))

# 20 条严格规则修订
extra = []
for p in sorted(glob.glob(os.path.join(OUT, '各册', '*_规则修订.csv'))):
    k = book_key(os.path.basename(p))
    for r in csv.DictReader(open(p, encoding='utf-8-sig')):
        if r.get('级别') == '严格' and k and len(extra) < 20:
            extra.append((k, r['编码'], r['页']))
print('规则严格抽样 %d 条' % len(extra))
extra_paths = []
for k, code, page in extra:
    fn = crop_one(k, int(page), code, 'RS')
    if fn:
        extra_paths.append((k, '规则严格', code, fn))

allp = paths + extra_paths
# montage：每张 6 行，行高按图片自适应，宽度统一
GROUPS = [allp[i:i+6] for i in range(0, len(allp), 6)]
manifest = []
for gi, g in enumerate(GROUPS, 1):
    ims = []
    for k, kind, code, fn in g:
        im = Image.open(fn).convert('RGB')
        ims.append((('%s|%s|%s' % (k, kind, code)), im))
    W = 1400
    scaled = []
    for label, im in ims:
        ratio = W / im.width
        scaled.append((label, im.resize((W, max(24, int(im.height * ratio))), Image.LANCZOS)))
    LAB = 26
    H = sum(im.height + LAB for _, im in scaled)
    canvas = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(canvas)
    y = 0
    for label, im in scaled:
        d.rectangle([0, y, W, y + LAB], fill=(240, 240, 240))
        d.text((6, y + 6), label, fill=(0, 0, 0))
        y += LAB
        canvas.paste(im, (0, y))
        y += im.height
    out = os.path.join(CROP, '_montage_%02d.png' % gi)
    canvas.save(out)
    manifest.append((out, [x[0] for x in g]))
    print('montage %d: %d 条 -> %s' % (gi, len(g), out))
with open(os.path.join(CROP, '_montage_清单.csv'), 'w', encoding='utf-8', newline='') as f:
    w = csv.writer(f); w.writerow(['montage', '条目'])
    for out, labels in manifest:
        for lb in labels:
            w.writerow([os.path.basename(out), lb])
with open(os.path.join(OUT, '抽检_60.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(hdr); w.writerows(data)
print('montage 张数', len(manifest))
