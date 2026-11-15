# -*- coding: utf-8 -*-
"""复现 66_book_boxes 在第14页的列判定，定位规则列混入工作内容的原因。"""
import json, re
from collections import defaultdict

p = r"D:\dsh\计价软件\standards\ocr2024_boxes\仿古建筑工程工程量计算标准-GBT50855-2024.blocks.jsonl"
bl = [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]
by_page = defaultdict(list)
for b in bl:
    by_page[b['page']].append(b)
HDR_KEYS = {'项目编码': 'code', '项目名称': 'name', '项目特征': 'feat', '计量单位': 'unit',
            '工程量计算规则': 'rule', '工作内容': 'work', '计算规则': 'rule', '单位': 'unit'}
DEF_X = {'code': (150, 330), 'name': (330, 505), 'feat': (505, 762),
         'unit': (762, 900), 'rule': (900, 1160), 'work': (1160, 1470)}


def col_bounds(hdr):
    cols = {}
    for b in hdr:
        t = b['text'].replace(' ', '')
        for k, v in HDR_KEYS.items():
            if k in t:
                cols.setdefault(v, (b['x0'] + b['x1']) / 2)
    print('  cols:', {k: round(v) for k, v in cols.items()}, 'hdr块数', len(hdr))
    if len(cols) < 3:
        return dict(DEF_X)
    xs = sorted(cols.items(), key=lambda kv: kv[1])
    bounds = {}
    for i, (k, c) in enumerate(xs):
        lo = 0 if i == 0 else (xs[i-1][1] + c) / 2
        hi = 10000 if i == len(xs) - 1 else (c + xs[i+1][1]) / 2
        bounds[k] = (lo, hi)
    for k, v in DEF_X.items():
        bounds.setdefault(k, v)
    return bounds


for page in (14,):
    bs = by_page[page]
    hdr = [b for b in bs if any(k in b['text'].replace(' ', '') for k in
                                ('项目编码', '计量单位', '工程量计算规则', '项目名称'))]
    print('page', page, 'hdr 块:')
    for b in hdr:
        print('   y=%.0f x=%.0f-%.0f %r' % (b['y0'], b['x0'], b['x1'], b['text'][:30]))
    bounds = col_bounds(hdr)
    print('  bounds:', {k: (round(v[0]), round(v[1])) for k, v in bounds.items()})
    hy = min(b['y0'] for b in hdr)
    body = [b for b in bs if b['y0'] > hy + 4]
    CODE_RE = re.compile(r'^\s*(\d{9})\s*$')

    def col_of(b):
        cx = (b['x0'] + b['x1']) / 2
        for k, (lo, hi) in bounds.items():
            if lo <= cx < hi:
                return k
        return None
    cb = [b for b in body if b['text'].strip() == '020101001'][0]
    print('  020101001 y=%.0f' % cb['y0'])
    for b in sorted([b for b in body if cb['y0'] - 40 <= b['y0'] <= cb['y0'] + 130],
                    key=lambda b: (b['y0'], b['x0'])):
        print('    y=%.0f x=%.0f-%.0f -> %-5s %r' % (b['y0'], b['x0'], b['x1'],
                                                    col_of(b), b['text'][:36]))
