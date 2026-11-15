# -*- coding: utf-8 -*-
"""2024 门禁重做（v3）：抽检改「本行 + 上下各一行」上下文裁图，目标行画红框；
同时导出 ±1 行窗口文本（单位列/规则列）作机器旁证。

输入：out\std2024\抽检_60.csv（63 条）、各册\*_规则修订.csv 前 20 条严格样本
输出：out\std2024\抽检_ctx\  裁图 + _montage_<n>.png + 窗口文本 CSV
"""
import os, csv, json, glob, re, statistics
from collections import defaultdict, Counter

OUT = r"D:\dsh\计价软件\out\std2024"
CTX = os.path.join(OUT, '抽检_ctx')
BOXD = r"D:\dsh\计价软件\standards\ocr2024_boxes"
PDFD = r"D:\dsh\计价软件\standards\official\2024"
os.makedirs(CTX, exist_ok=True)

FILES = {'仿古': 'GBT50855', '园林': 'GBT50858', '城市轨道交通': 'GBT50861',
         '市政': 'GBT50857', '房屋': 'GBT50854', '构筑物': 'GBT50860', '爆破': 'GBT50862',
         '矿山': 'GBT50859', '通用安装': 'GBT50856'}
PDF = {}
for p in glob.glob(os.path.join(PDFD, '*.pdf')):
    for k, c in FILES.items():
        if c in os.path.basename(p):
            PDF.setdefault(k, p)


def book_key(name):
    for k in ('城市轨道交通', '通用安装', '构筑物', '仿古', '园林', '市政', '房屋', '爆破', '矿山'):
        if k in name:
            return k
    return None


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
print('行高:', {k: round(v, 1) for k, v in RH.items()})

UNIT_RE = re.compile(r'^(m2|m3|m²|m³|㎡|㎥|m|个|台|套|根|件|樘|t|kg|座|处|项|组|块|只|副|束|榀|张|条|间|延长米)$')
HDR = {'项目编码': 'code', '项目名称': 'name', '项目特征': 'feat', '计量单位': 'unit',
       '工程量计算规则': 'rule', '工作内容': 'work'}


def page_bounds(page_bs):
    cols = {}
    for b in page_bs:
        t = b['text'].replace(' ', '')
        for k, v in HDR.items():
            if k in t and len(t) <= 12:
                cols[v] = (b['x0'] + b['x1']) / 2
    if len(cols) < 3:
        return None
    xs = sorted(cols.items(), key=lambda kv: kv[1])
    bd = {}
    for i, (k, c) in enumerate(xs):
        lo = 0 if i == 0 else (xs[i - 1][1] + c) / 2
        hi = 99999 if i == len(xs) - 1 else (c + xs[i + 1][1]) / 2
        bd[k] = (lo, hi)
    return bd


def find_code(k, page, code):
    for b in BL[k]:
        if b['page'] == page and b['text'].strip() == code:
            return b
    for b in BL[k]:
        if b['page'] == page and code in b['text']:
            return b
    return None


def window_text(k, page, y0, lo_y, hi_y):
    bs = [b for b in BL[k] if b['page'] == page and lo_y <= b['y0'] <= hi_y]
    bd = page_bounds([b for b in BL[k] if b['page'] == page and b['y0'] < y0])
    units, rules, works, rows = [], [], [], []
    for b in sorted(bs, key=lambda b: (b['y0'], b['x0'])):
        t = b['text'].strip()
        if not t:
            continue
        cx = (b['x0'] + b['x1']) / 2
        rows.append('%d|%.0f:%s' % (b['page'], b['y0'], t))
        if UNIT_RE.match(t):
            units.append('%s@%d' % (t, round(b['y0'])))
        if bd:
            for kk, (lo, hi) in bd.items():
                if lo <= cx < hi:
                    if kk == 'rule':
                        rules.append(t)
                    elif kk == 'work':
                        works.append(t)
                    break
    return ' / '.join(units), ''.join(rules), ''.join(works)


def crop(k, page, code, tag):
    b = find_code(k, page, code)
    if b is None or k not in PDF:
        return None, ''
    rh = RH[k]
    doc = fitz.open(PDF[k])
    if not (1 <= page <= doc.page_count):
        doc.close()
        return None, ''
    pg = doc[page - 1]
    scale = 595.0 / (MAXX[k] + 20.0)
    y0 = b['y0']
    top = max(0.0, (y0 - 1.6 * rh) * scale)
    bot = min(pg.rect.height, (y0 + 1.7 * rh) * scale)
    clip = fitz.Rect(28, top, pg.rect.width - 4, bot)
    pix = pg.get_pixmap(dpi=200, clip=clip)
    doc.close()
    from PIL import Image, ImageDraw
    im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    d = ImageDraw.Draw(im)
    # 目标行红框：block 坐标 y0..y0+rh 映射回 crop 内像素
    r_top = (y0 * scale - top) * 200 / 72.0
    r_bot = ((y0 + rh) * scale - top) * 200 / 72.0
    d.rectangle([0, max(0, r_top), im.width - 1, min(im.height - 1, r_bot)], outline=(220, 0, 0), width=3)
    fn = os.path.join(CTX, '_ctx_%s_%s_%s_p%03d.png' % (k, tag, code, page))
    im.save(fn)
    lo_y, hi_y = y0 - 1.2 * rh, y0 + 2.2 * rh
    wu, wr, ww = window_text(k, page, y0, lo_y, hi_y)
    return fn, (wu, wr, ww)


try:
    import pymupdf as fitz
except Exception:
    import fitz

# ---- 63 条抽检 ----
rows = list(csv.DictReader(open(os.path.join(OUT, '抽检_60.csv'), encoding='utf-8-sig')))
jobs = []
for r in rows:
    k = book_key(r['册']) or r['册']
    jobs.append(dict(kind='抽检', book=k, tag='U' if r['类别'] == '单位' else 'R',
                     code=r['编码'], name=r['名称'], page=int(r['出处页']),
                     level=r['判定级别'], pending=r['待核值'], row=r))

# ---- 20 条严格规则修订专用样本 ----
extra = []
for p in sorted(glob.glob(os.path.join(OUT, '各册', '*_规则修订.csv'))):
    k = book_key(os.path.basename(p))
    if not k:
        continue
    for r in csv.DictReader(open(p, encoding='utf-8-sig')):
        if r.get('级别') == '严格' and len(extra) < 20:
            extra.append((k, r))
for k, r in extra:
    jobs.append(dict(kind='严格20', book=k, tag='RS', code=r['编码'], name=r['名称'],
                     page=int(r['页']), level='严格', pending='相似度=%s' % r['相似度'], row=r))

print('待裁 %d 条（抽检 %d + 严格20 %d）' % (len(jobs), len(rows), len(extra)))

out_rows = []
for j in jobs:
    fn, win = crop(j['book'], j['page'], j['code'], j['tag'])
    j['img'] = fn
    wu, wr, ww = win if win else ('', '', '')
    j['wu'], j['wr'], j['ww'] = wu, wr, ww
    out_rows.append([j['kind'], j['book'], j['tag'], j['code'], j['name'], j['page'],
                     j['level'], j['pending'], os.path.basename(fn) if fn else '',
                     wu, wr[:300], ww[:200]])

with open(os.path.join(OUT, '上下文窗口_证据.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['样本组', '册', '类别', '编码', '名称', '页', '原判定级别', '待核值', '上下文裁图',
                '窗口内单位块', '窗口内规则列文本', '窗口内工作内容列文本'])
    w.writerows(out_rows)

# montage：5 条一张
from PIL import Image, ImageDraw, ImageFont
ok = [j for j in jobs if j['img']]
W = 1500
LAB = 30
G = [ok[i:i + 5] for i in range(0, len(ok), 5)]
man = []
for gi, g in enumerate(G, 1):
    ims = []
    for j in g:
        im = Image.open(j['img']).convert('RGB')
        rt = W / im.width
        ims.append(('%s|%s|%s|%s|p%s' % (j['book'], '单位' if j['tag'] == 'U' else ('规则' if j['tag'] == 'R' else '严格'),
                                          j['code'], j['name'], j['page']),
                    im.resize((W, max(40, int(im.height * rt))), Image.LANCZOS)))
    H = sum(im.height + LAB for _, im in ims)
    cv = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(cv)
    y = 0
    for label, im in ims:
        d.rectangle([0, y, W, y + LAB], fill=(235, 235, 235))
        d.text((6, y + 8), label, fill=(0, 0, 0))
        y += LAB
        cv.paste(im, (0, y))
        y += im.height
    fn = os.path.join(CTX, '_ctxmontage_%02d.png' % gi)
    cv.save(fn)
    man.append((fn, ['%s|%s|%s' % (j['book'], j['tag'], j['code']) for j in g]))
print('montage %d 张' % len(man))
with open(os.path.join(CTX, '_ctxmontage_清单.csv'), 'w', encoding='utf-8', newline='') as f:
    w = csv.writer(f)
    w.writerow(['montage', '条目'])
    for fn, labels in man:
        for lb in labels:
            w.writerow([os.path.basename(fn), lb])
