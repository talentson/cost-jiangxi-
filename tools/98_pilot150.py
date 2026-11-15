# -*- coding: utf-8 -*-
"""2024 三册试点（房建/安装/市政 各 50 条）：人工核 单位 与 计算规则，出修正表。

背景（2026-11-09 取证）：2024 清单库明文**没有**计量单位与计算规则——
  单位/规则只在 `数据\\清单数据.dat`（magic 6B5EF4367E38B492，熵 8.00）与 `数据\\清单基本信息.GSP`（A 型 00 00 00 01+16B）里，加密不可读；
  明文只有 `清单索引.Index`（编码+名称）与 `指引库\\内容指引.dat`（项目特征/工作内容，2,270 条）。
所以 2024 不再全量重抽，只做三册 150 条试点核对。

产出 out\\std2024\\试点150\\ 裁图 + montage + 试样本清单.csv
"""
import os, csv, json, glob, re, statistics
from collections import defaultdict

OUT = r"D:\dsh\计价软件\out\std2024"
V8 = os.path.join(OUT, '各册_v8')
PILOT = os.path.join(OUT, '试点150')
BOX = r"D:\dsh\计价软件\standards\ocr2024_boxes"
PDF = r"D:\dsh\计价软件\standards\official\2024"
os.makedirs(PILOT, exist_ok=True)

BOOKS = {'房屋': 'GBT50854', '通用安装': 'GBT50856', '市政': 'GBT50857'}
PDFS = {}
for p in glob.glob(os.path.join(PDF, '*.pdf')):
    for k, c in BOOKS.items():
        if c in os.path.basename(p):
            PDFS[k] = p


def book_key(name):
    for k in ('通用安装', '房屋', '市政'):
        if k in name:
            return k
    return None


BL, RH, MAXX = {}, {}, {}
for p in glob.glob(os.path.join(BOX, '*.blocks.jsonl')):
    k = book_key(os.path.basename(p))
    if not k:
        continue
    bl = [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]
    BL[k] = bl
    MAXX[k] = max(b['x1'] for b in bl)
    byp = defaultdict(list)
    for b in bl:
        t = b['text'].strip()
        if t.isdigit() and len(t) == 9:
            byp[b['page']].append(b['y0'])
    ds = []
    for _, ys in byp.items():
        ys.sort()
        ds += [ys[i + 1] - ys[i] for i in range(len(ys) - 1) if 0 < ys[i + 1] - ys[i] < 320]
    RH[k] = statistics.median(ds) if ds else 60.0

# 选样：按编码排序后等距取 50
samples = []
for k in ('房屋', '通用安装', '市政'):
    p = None
    for f in os.listdir(V8):
        if f.endswith('_项目.csv') and book_key(f) == k:
            p = os.path.join(V8, f)
    rows = sorted(csv.DictReader(open(p, encoding='utf-8-sig')), key=lambda r: r['项目编码'])
    n = 50
    step = len(rows) / float(n)
    for i in range(n):
        r = rows[min(int(i * step), len(rows) - 1)]
        samples.append(dict(book=k, code=r['项目编码'], name=r['项目名称_索引'],
                            page=int(r['出处页']), unit=r['计量单位_OCR'] or '',
                            usrc=r['unit_src'] or '', rule=r['工程量计算规则_OCR'] or '',
                            rjudge=r['规则判定'] or '', sim=r['规则相似度'] or ''))
print('样本 %d 条：%s' % (len(samples), {k: sum(1 for s in samples if s['book'] == k) for k in BOOKS}))


def find_code(k, page, code):
    cand = [b for b in BL[k] if b['page'] == page and (b['text'].strip() == code or code in b['text'])]
    if not cand:
        return None
    xs = sorted((b['x0'] + b['x1']) / 2 for b in BL[k] if b['page'] == page)
    cut = xs[int(len(xs) * 0.4)]
    left = [b for b in cand if (b['x0'] + b['x1']) / 2 <= cut]
    return (left or cand)[0]


try:
    import pymupdf as fitz
except Exception:
    import fitz
from PIL import Image, ImageDraw

ok = []
for s in samples:
    k = s['book']
    b = find_code(k, s['page'], s['code'])
    if b is None or k not in PDFS:
        s['img'] = None
        continue
    rh = RH[k]
    doc = fitz.open(PDFS[k])
    if not (1 <= s['page'] <= doc.page_count):
        doc.close(); s['img'] = None; continue
    pg = doc[s['page'] - 1]
    scale = 595.0 / (MAXX[k] + 20.0)
    cy = (b['y0'] + b['y1']) / 2.0
    # 精确行带：上/下相邻编码为界（编码在行顶），再上下各留 18%% 余量
    ys = sorted(bb['y0'] for bb in BL[k] if bb['page'] == s['page']
                and bb['text'].strip().isdigit() and len(bb['text'].strip()) == 9)
    prev_y = max([y for y in ys if y < cy - 1], default=None)
    next_y = min([y for y in ys if y > cy + 1], default=None)
    rtop = prev_y if prev_y is not None else cy - 0.7 * rh
    rbot = next_y if next_y is not None else cy + 0.7 * rh
    pad = 0.18 * (rbot - rtop)
    top = max(0.0, (rtop - pad) * scale)
    bot = min(pg.rect.height, (rbot + 1.4 * pad) * scale)
    clip = fitz.Rect(150 * scale, top, pg.rect.width - 4, bot)
    pix = pg.get_pixmap(dpi=220, clip=clip)
    doc.close()
    im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    d = ImageDraw.Draw(im)
    rt = (rtop * scale - top) * 220 / 72.0
    rb = (rbot * scale - top) * 220 / 72.0
    d.rectangle([0, max(0, rt), im.width - 1, min(im.height - 1, rb)], outline=(210, 0, 0), width=3)
    fn = os.path.join(PILOT, '_p_%s_%s_p%03d.png' % (k, s['code'], s['page']))
    im.save(fn)
    s['img'] = fn
    ok.append(s)

with open(os.path.join(PILOT, '试样本清单.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['册', '编码', '名称', '页', 'OCR单位', 'unit_src', 'OCR规则', '规则判定', '相似度', '裁图'])
    for s in samples:
        w.writerow([s['book'], s['code'], s['name'], s['page'], s['unit'], s['usrc'],
                    s['rule'][:200], s['rjudge'], s['sim'], os.path.basename(s['img']) if s['img'] else ''])
print('裁图 %d/%d' % (len(ok), len(samples)))

# montage：8 条一张（标签两行）
W = 1600
LB = 40
G = [ok[i:i + 12] for i in range(0, len(ok), 12)]
for gi, g in enumerate(G, 1):
    ims = []
    for s in g:
        im = Image.open(s['img']).convert('RGB')
        r = W / im.width
        im2 = im.resize((W, max(30, int(im.height * r))), Image.LANCZOS)
        lab1 = '%s %s %s p%s' % (s['book'], s['code'], s['name'][:14], s['page'])
        lab2 = 'OCR单位=%s 规则=%s' % (s['unit'] or '(空)', (s['rule'] or '(空)')[:46])
        ims.append(((lab1, lab2), im2))
    H = sum(im.height + LB for _, im in ims)
    cv = Image.new('RGB', (W, H), 'white')
    dd = ImageDraw.Draw(cv)
    y = 0
    for (l1, l2), im in ims:
        dd.rectangle([0, y, W, y + LB], fill=(232, 232, 232))
        dd.text((6, y + 5), l1, fill=(0, 0, 0))
        dd.text((6, y + 22), l2[:200], fill=(30, 30, 120))
        y += LB
        cv.paste(im, (0, y))
        y += im.height
    cv.save(os.path.join(PILOT, '_montage_%02d.png' % gi))
print('montage %d 张' % len(G))
