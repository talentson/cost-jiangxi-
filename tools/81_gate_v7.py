# -*- coding: utf-8 -*-
"""2024 门禁 v7：按 v7 判定重抽样本 + 本行±1 行上下文裁图 + 窗口文本旁证。

样本：
  A 门禁 63 条：每册 7 条（单位修订 3 + 规则修订 4；严格优先，规则取相似度最低）
  B 严格规则 20 条：九册分层（按各册严格规则数比例分配，册内等距取，非随机、可复现）
输出 out\std2024\抽检_v7\ 裁图 + _montage_XX.png + 样本表.csv + 上下文窗口.csv
"""
import os, csv, json, glob, re, statistics
from collections import defaultdict

OUT = r"D:\dsh\计价软件\out\std2024"
V7 = os.path.join(OUT, '各册_v7')
CTX = os.path.join(OUT, '抽检_v7')
BOXD = r"D:\dsh\计价软件\standards\ocr2024_boxes"
PDFD = r"D:\dsh\计价软件\standards\official\2024"
os.makedirs(CTX, exist_ok=True)

FILES = {'仿古': 'GBT50855', '园林': 'GBT50858', '城市轨道交通': 'GBT50861',
         '市政': 'GBT50857', '房屋': 'GBT50854', '构筑物': 'GBT50860', '爆破': 'GBT50862',
         '矿山': 'GBT50859', '通用安装': 'GBT50856'}
ORDER = ['仿古', '园林', '城市轨道交通', '市政', '房屋', '构筑物', '爆破', '矿山', '通用安装']
PDF = {}
for p in glob.glob(os.path.join(PDFD, '*.pdf')):
    for k, c in FILES.items():
        if c in os.path.basename(p):
            PDF.setdefault(k, p)


def book_key(name):
    for k in ORDER:
        if k in name:
            return k
    return None


HDR_KEYS = {'项目编码': 'code', '项目名称': 'name', '项目特征': 'feat', '计量单位': 'unit',
            '工程量计算规则': 'rule', '工作内容': 'work'}
BL, RH, MAXX = {}, {}, {}
for p in glob.glob(os.path.join(BOXD, '*.blocks.jsonl')):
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
        ds += [ys[i + 1] - ys[i] for i in range(len(ys) - 1) if 0 < ys[i + 1] - ys[i] < 300]
    RH[k] = statistics.median(ds) if ds else 60.0


def header_blocks(bs):
    cand = []
    for b in bs:
        t = b['text'].replace(' ', '')
        if not t or len(t) > 10 or (b['x1'] - b['x0']) > 220:
            continue
        hits = [v for kk, v in HDR_KEYS.items() if kk in t]
        if len(hits) == 1:
            cand.append((b, hits[0]))
    if not cand:
        return []
    ymin = min(b['y0'] for b, _ in cand)
    return [b for b, _ in cand if b['y0'] <= ymin + 20]


def col_bounds(hdr):
    cols = {}
    for b in hdr:
        t = b['text'].replace(' ', '')
        for kk, v in HDR_KEYS.items():
            if kk in t and len(t) <= 10:
                cols.setdefault(v, (b['x0'] + b['x1']) / 2)
    if len(cols) < 3:
        return None
    xs = sorted(cols.items(), key=lambda kv: kv[1])
    bd = {}
    for i, (kk, c) in enumerate(xs):
        lo = 0 if i == 0 else (xs[i - 1][1] + c) / 2
        hi = 99999 if i == len(xs) - 1 else (c + xs[i + 1][1]) / 2
        bd[kk] = (lo, hi)
    return bd


def find_code(k, page, code):
    """取本页编码列（x 中心最左 40%）里、y 最接近表体的块；排除正文引用。"""
    cand = [b for b in BL[k] if b['page'] == page and (b['text'].strip() == code or code in b['text'])]
    if not cand:
        return None
    xs = sorted((b['x0'] + b['x1']) / 2 for b in BL[k] if b['page'] == page)
    cut = xs[int(len(xs) * 0.4)]
    left = [b for b in cand if (b['x0'] + b['x1']) / 2 <= cut]
    return (left or cand)[0]


PERPAGE = {}
for k in BL:
    byp = defaultdict(list)
    for b in BL[k]:
        byp[b['page']].append(b)
    PERPAGE[k] = byp


def window_evidence(k, page, y0, lo_y, hi_y, target_unit, target_rule):
    bs = [b for b in BL[k] if b['page'] == page and lo_y <= b['y0'] <= hi_y]
    hdr = header_blocks([b for b in BL[k] if b['page'] == page and b['y0'] < y0])
    bd = col_bounds(hdr) if hdr else None
    units, rules, works = [], [], []
    for b in sorted(bs, key=lambda b: (b['y0'], b['x0'])):
        t = b['text'].strip()
        if not t:
            continue
        cx = (b['x0'] + b['x1']) / 2
        if bd:
            for kk, (lo, hi) in bd.items():
                if lo <= cx < hi:
                    if kk == 'unit':
                        units.append('%.0f:%s' % (b['y0'], t))
                    elif kk == 'rule':
                        rules.append('%.0f:%s' % (b['y0'], t))
                    elif kk == 'work':
                        works.append('%.0f:%s' % (b['y0'], t))
                    break
    ut = ''.join(units)
    rt = ''.join(rules)
    return (' / '.join(units), rt, ''.join(works),
            'Y' if target_unit and target_unit in ut else ('N' if target_unit else '-'),
            'Y' if target_rule and target_rule[:12] in rt else ('N' if target_rule else '-'))


try:
    import pymupdf as fitz
except Exception:
    import fitz
from PIL import Image, ImageDraw


def crop(k, page, code, tag):
    b = find_code(k, page, code)
    if b is None or k not in PDF:
        return None
    rh = RH[k]
    doc = fitz.open(PDF[k])
    if not (1 <= page <= doc.page_count):
        doc.close()
        return None
    pg = doc[page - 1]
    scale = 595.0 / (MAXX[k] + 20.0)
    y0 = b['y0']
    cy = (b['y0'] + b['y1']) / 2.0
    top = max(0.0, (cy - 1.9 * rh) * scale)
    bot = min(pg.rect.height, (cy + 2.1 * rh) * scale)
    clip = fitz.Rect(150 * scale, top, pg.rect.width - 4, bot)
    pix = pg.get_pixmap(dpi=200, clip=clip)
    doc.close()
    im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    d = ImageDraw.Draw(im)
    cy = (b['y0'] + b['y1']) / 2.0
    r_top = ((cy - rh / 2.0) * scale - top) * 200 / 72.0
    r_bot = ((cy + rh / 2.0) * scale - top) * 200 / 72.0
    d.rectangle([0, max(0, r_top), im.width - 1, min(im.height - 1, r_bot)], outline=(210, 0, 0), width=3)
    fn = os.path.join(CTX, '_ctx_%s_%s_%s_p%03d.png' % (k, tag, code, page))
    im.save(fn)
    return fn


# ---------- 样本 A：每册 7 条（单位 3 + 规则 4） ----------
samples = []
for k in ORDER:
    p = None
    for f in os.listdir(V7):
        if f.endswith('_项目.csv') and book_key(f) == k:
            p = os.path.join(V7, f)
    if not p:
        continue
    data = list(csv.DictReader(open(p, encoding='utf-8-sig')))
    units = [r for r in data if r['单位判定'] == '修订']
    rules = [r for r in data if r['规则判定'] in ('局部修订', '重大修订')]
    us = sorted(units, key=lambda r: (r['单位判定级别'] != '严格', r['unit_src'] != 'strict'))
    rs = sorted(rules, key=lambda r: (r['规则来源级别'] != '严格', float(r['规则相似度'] or 1)))
    # 等距取，避免全是同章
    def spread(lst, n):
        if not lst:
            return []
        if len(lst) <= n:
            return lst
        step = len(lst) / float(n)
        return [lst[int(i * step)] for i in range(n)]
    for r in spread(us, 3):
        samples.append(dict(grp='门禁', book=k, kind='单位', code=r['项目编码'], name=r['项目名称_索引'],
                            page=int(r['出处页']), level=r['单位判定级别'],
                            pending='2013=%s / 2024=%s' % (r['计量单位_2013基线'], r['计量单位_OCR']),
                            unit=r['计量单位_OCR'], rule=r['工程量计算规则_OCR']))
    for r in spread(rs, 4):
        samples.append(dict(grp='门禁', book=k, kind='规则', code=r['项目编码'], name=r['项目名称_索引'],
                            page=int(r['出处页']), level=r['规则来源级别'],
                            pending='相似度=%s(%s)' % (r['规则相似度'], r['规则判定']),
                            unit=r['计量单位_OCR'], rule=r['工程量计算规则_OCR']))

# ---------- 样本 B：20 条严格规则，跨九册分层 ----------
strict_by_book = {}
for k in ORDER:
    p = None
    for f in os.listdir(V7):
        if f.endswith('_规则修订.csv') and book_key(f) == k:
            p = os.path.join(V7, f)
    if not p:
        continue
    rows = [r for r in csv.DictReader(open(p, encoding='utf-8-sig')) if r['级别'] == '严格']
    strict_by_book[k] = sorted(rows, key=lambda r: r['编码'])

ALLOC = {'仿古': 3, '园林': 2, '城市轨道交通': 2, '市政': 3, '房屋': 3, '构筑物': 2,
         '爆破': 1, '矿山': 1, '通用安装': 3}
for k, n in ALLOC.items():
    rows = strict_by_book.get(k, [])
    if not rows:
        continue
    idx = [int(i * len(rows) / float(n)) for i in range(min(n, len(rows)))]
    for i in idx:
        r = rows[min(i, len(rows) - 1)]
        samples.append(dict(grp='严格20', book=k, kind='规则严格', code=r['编码'], name=r['名称'],
                            page=int(r['页']), level='严格', pending='相似度=%s' % r['相似度'],
                            unit='', rule=r['2024_OCR']))

print('样本 %d 条：门禁 %d + 严格20 %d' % (len(samples), sum(1 for s in samples if s['grp'] == '门禁'),
                                    sum(1 for s in samples if s['grp'] == '严格20')))

recs = []
for s in samples:
    tag = {'单位': 'U', '规则': 'R', '规则严格': 'RS'}[s['kind']]
    fn = crop(s['book'], s['page'], s['code'], tag)
    s['img'] = fn
    if fn is None:
        s.update(wu='', wr='', ww='', hit_u='-', hit_r='-')
        continue
    b = find_code(s['book'], s['page'], s['code'])
    rh = RH[s['book']]
    wu, wr, ww, hu, hr = window_evidence(s['book'], s['page'], b['y0'],
                                         b['y0'] - 1.2 * rh, b['y0'] + 2.2 * rh,
                                         s['unit'], s['rule'])
    s.update(wu=wu, wr=wr, ww=ww, hit_u=hu, hit_r=hr)
    recs.append(s)

with open(os.path.join(CTX, '样本表.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['样本组', '册', '类别', '编码', '名称', '页', '原判定级别', '待核值',
                '裁图', '窗口内单位块', '窗口内规则列', '窗口内工作内容列', '单位命中', '规则命中'])
    for s in samples:
        w.writerow([s['grp'], s['book'], s['kind'], s['code'], s['name'], s['page'], s['level'],
                    s['pending'], os.path.basename(s['img']) if s['img'] else '',
                    s.get('wu', ''), (s.get('wr', '') or '')[:400], (s.get('ww', '') or '')[:200],
                    s.get('hit_u', ''), s.get('hit_r', '')])

ok = [s for s in samples if s['img']]
W = 1500
LAB = 30
G = [ok[i:i + 6] for i in range(0, len(ok), 6)]
for gi, g in enumerate(G, 1):
    ims = []
    for s in g:
        im = Image.open(s['img']).convert('RGB')
        rt = W / im.width
        ims.append(('%s|%s|%s|%s|p%s' % (s['book'], s['kind'], s['code'], s['name'][:10], s['page']),
                    im.resize((W, max(40, int(im.height * rt))), Image.LANCZOS)))
    H = sum(im.height + LAB for _, im in ims)
    cv = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(cv)
    y = 0
    for label, im in ims:
        d.rectangle([0, y, W, y + LAB], fill=(232, 232, 232))
        d.text((6, y + 8), label, fill=(0, 0, 0))
        y += LAB
        cv.paste(im, (0, y))
        y += im.height
    cv.save(os.path.join(CTX, '_montage_%02d.png' % gi))
print('montage %d 张；命中统计 单位 %s / 规则 %s'
      % (len(G), dict(__import__('collections').Counter(s.get('hit_u') for s in samples)),
         dict(__import__('collections').Counter(s.get('hit_r') for s in samples))))
