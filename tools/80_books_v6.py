# -*- coding: utf-8 -*-
"""九册 2024 国标 坐标版抽取 v6 —— 修 v5 的致命列边界 bug。

v5 缺陷（实证 仿古 p14）：
  页面标题长句块「A.1.1砌砖墙工程量清单项目设置、项目特征描述的内容、计量单位及工程量计算规则应按表A.1.1的规定执行。」
  同时含 项目特征 / 计量单位 / 工程量计算规则 三个列名，被 HDR 过滤器当成表头块，
  cols.setdefault 把 feat/unit/rule 全指向该块中心 x=801 → unit=(801,801) 空区间、
  rule=(801,10000) 一直吃到页右缘 → **工作内容列文本被并进规则列**，造成大量假「规则修订」。

v6 修正：
  1) 表头块须「短」(去空格≤10字) 且「窄」(宽≤220)，且只命中一个列名；
  2) 每页取 y 最小的一簇表头（±20）定列，不混入正文块；
  3) 行窗/单位两级/规则 diff 与 v5 口径一致，便于对照。

输出 out\std2024\各册_v6\（不覆盖 v5），并打印 v5→v6 对照。
"""
import os, re, csv, json, io, sqlite3, difflib, glob
from collections import Counter, defaultdict

BOXDIR = r"D:\dsh\计价软件\standards\ocr2024_boxes"
OUT = r"D:\dsh\计价软件\out\std2024\各册_v7"
OLD = r"D:\dsh\计价软件\out\std2024\各册"
BQ = r"D:\dsh\计价软件\out\jiangxi_bq.db"
SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
os.makedirs(OUT, exist_ok=True)

HDR_KEYS = {'项目编码': 'code', '项目名称': 'name', '项目特征': 'feat', '计量单位': 'unit',
            '工程量计算规则': 'rule', '工作内容': 'work'}
DEF_X = {'code': (150, 330), 'name': (330, 505), 'feat': (505, 762),
         'unit': (762, 900), 'rule': (900, 1160), 'work': (1160, 1470)}
CODE_RE = re.compile(r'^\s*(\d{9})\s*$')
UNIT_RE = re.compile(r'^[\s．.、]*(m2|m3|m²|m³|㎡|㎥|m|个|台|套|根|件|樘|t|kg|座|处|项|组|块|只|副|束|榀|张|条|间|延长米|m2/m|m3/m)\s*$')
NOISE = ('浏览专用', '住房城乡建设部', '信息公开', '续表', '项目编码', '项目名称', '项目特征',
         '计量单位', '工程量计算规则', '工作内容', '页码')


def norm_unit(u):
    return (u.replace('²', '2').replace('³', '3').replace('㎡', 'm2').replace('㎥', 'm3')
             .replace('m3m', 'm3').replace('m2m', 'm2').strip())


def is_noise(t):
    return (not t) or any(n in t for n in NOISE) or re.fullmatch(r'[·\d\-—.\s]+', t) is not None


def header_blocks(bs):
    """只收「短、窄、单列名」块，取 y 最小一簇。"""
    cand = []
    for b in bs:
        t = b['text'].replace(' ', '')
        if not t or len(t) > 10:
            continue
        if (b['x1'] - b['x0']) > 220:
            continue
        hits = [v for k, v in HDR_KEYS.items() if k in t]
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
        for k, v in HDR_KEYS.items():
            if k in t and len(t) <= 10:
                cols.setdefault(v, (b['x0'] + b['x1']) / 2)
    if len(cols) < 3:
        return dict(DEF_X)
    xs = sorted(cols.items(), key=lambda kv: kv[1])
    bounds = {}
    for i, (k, c) in enumerate(xs):
        lo = 0 if i == 0 else (xs[i - 1][1] + c) / 2
        hi = 10000 if i == len(xs) - 1 else (c + xs[i + 1][1]) / 2
        bounds[k] = (lo, hi)
    for k, v in DEF_X.items():
        bounds.setdefault(k, v)
    return bounds


def col_of(b, bounds):
    cx = (b['x0'] + b['x1']) / 2
    for k, (lo, hi) in bounds.items():
        if lo <= cx < hi:
            return k
    return None


con = sqlite3.connect(BQ)
con.row_factory = sqlite3.Row
g24 = {r['code']: r['name'] for r in con.execute("SELECT code,name FROM bq_index WHERE lib='2024'")}
g13 = {r['code']: dict(r) for r in con.execute("SELECT code,name,unit,rule FROM bq_item WHERE lib='2013'")}
base = {}
p1 = os.path.join(SJ, '清单计算规则.csv')
if os.path.exists(p1):
    for row in csv.DictReader(open(p1, encoding='utf-8-sig')):
        c = (row.get('清单编码') or '').strip(); r = (row.get('工程量计算规则') or '').strip()
        if c and r:
            base.setdefault(c, r)
p2 = os.path.join(SJ, 'std13', '13清单项目.csv')
if os.path.exists(p2):
    for row in csv.DictReader(open(p2, encoding='utf-8-sig')):
        c = next(((row[k] or '').strip() for k in row if '编码' in k), '')
        r = next(((row[k] or '').strip() for k in row if '规则' in k), '')
        if c and r:
            base.setdefault(c, r)
print('索引 %d；2013 单位基线 %d；规则基线 %d' % (len(g24), len(g13), len(base)))


def norm(s):
    s = re.sub(r'\s+', '', s or '')
    return re.sub(r'[，。；：、（）()\[\]【】,.;:!?—“”"\'’]', '', s)


def name_verdict(a, b):
    a2 = re.sub(r'\s+', '', a or ''); b2 = re.sub(r'\s+', '', b or '')
    if not a2 or not b2:
        return 'OCR名空(用索引名)', None
    if a2 == b2:
        return '一致', 1.0
    if a2 in b2 or b2 in a2:
        return 'OCR断行', difflib.SequenceMatcher(None, a2, b2).ratio()
    return 'OCR串列/待核实', difflib.SequenceMatcher(None, a2, b2).ratio()


def run_book(path):
    book = os.path.basename(path).replace('.blocks.jsonl', '')
    blocks = [json.loads(l) for l in open(path, encoding='utf-8') if l.strip()]
    by_page = defaultdict(list)
    for b in blocks:
        by_page[b['page']].append(b)
    for p in by_page:
        by_page[p].sort(key=lambda b: (b['y0'], b['x0']))
    items, prev_last = [], None
    header_pages = 0
    last_bounds = None
    for page in sorted(by_page):
        bs = by_page[page]
        hdr = header_blocks(bs)
        if hdr:
            bounds = col_bounds(hdr)
            header_pages += 1
            last_bounds = bounds
        else:
            bounds = dict(last_bounds) if last_bounds else dict(DEF_X)
        hy = min((b['y0'] for b in hdr), default=0)
        body = [b for b in bs if b['y0'] > hy + 4] if hdr else bs
        codes = sorted([b for b in body if col_of(b, bounds) == 'code' and CODE_RE.match(b['text'])],
                       key=lambda b: b['y0'])
        if not codes:
            cand = [b for b in body if CODE_RE.match(b['text'])]
            if cand:
                xs = sorted((b['x0'] + b['x1']) / 2 for b in cand)
                cut = xs[int(len(xs) * 0.35)] if len(xs) > 3 else 420
                codes = sorted([b for b in cand if (b['x0'] + b['x1']) / 2 <= max(cut, 420)],
                               key=lambda b: b['y0'])
        ys = [c['y0'] for c in codes]
        windows = []
        for i, y in enumerate(ys):
            lo = y - 40 if i == 0 else (ys[i - 1] + y) / 2
            hi = (y + ys[i + 1]) / 2 if i + 1 < len(ys) else y + 260
            windows.append((lo, hi))
        if prev_last is not None and codes:
            for b in body:
                if b['y0'] < windows[0][0]:
                    t = b['text'].strip()
                    k = col_of(b, bounds)
                    if k and k != 'code' and not is_noise(t):
                        prev_last['cols'][k].append((b['y0'], t))
                        prev_last['spill'] = 'Y'
        for i, cb in enumerate(codes):
            lo, hi = windows[i]
            row = dict(code=cb['text'].strip(), page=page, code_y=cb['y0'],
                       cols=defaultdict(list), spill='N')
            for b in body:
                if b is cb or not (lo <= b['y0'] < hi):
                    continue
                t = b['text'].strip()
                if is_noise(t):
                    continue
                k = col_of(b, bounds)
                if not k or k == 'code':
                    continue
                if k == 'unit' and not UNIT_RE.match(t):
                    continue
                row['cols'][k].append((b['y0'], t))
            items.append(row)
            prev_last = row

    units = defaultdict(list)
    for page, bs in by_page.items():
        for b in bs:
            if UNIT_RE.match(b['text'].strip()):
                units[page].append((b['y0'], norm_unit(b['text'].strip())))
    for p in units:
        units[p].sort()

    best = {}
    for r in items:
        sc = sum(len(x[1]) for k in ('name', 'feat', 'unit', 'rule', 'work') for x in r['cols'].get(k, []))
        if r['code'] not in best or sc > best[r['code']][0]:
            best[r['code']] = (sc, r)

    recs = []
    for code, (sc, r) in sorted(best.items()):
        ub = [t for (_, t) in r['cols'].get('unit', []) if t.strip()]
        nxt = r['code_y'] + 260
        if len(ub) == 1:
            unit, usrc = norm_unit(ub[0]), 'strict'
        elif len(ub) > 1:
            unit, usrc = norm_unit(ub[0]), 'multi'
        else:
            cm = [(y, u) for (y, u) in units.get(r['page'], []) if r['code_y'] - 60 <= y <= nxt + 60]
            cf = [(y, u) for (y, u) in units.get(r['page'], []) if y <= r['code_y'] + 30]
            if cm:
                unit, usrc = cm[0][1], 'merge'
            elif cf:
                unit, usrc = cf[-1][1], 'fill'
            else:
                unit, usrc = '', ''
        rule_blocks = r['cols'].get('rule', [])
        rule_txt = ''.join(t for (_, t) in sorted(rule_blocks))
        rule_strict = 'Y' if (rule_blocks and r['spill'] == 'N') else ('候选' if rule_blocks else '无')
        name_ocr = ''.join(t for (_, t) in sorted(r['cols'].get('name', [])))
        recs.append(dict(code=code, page=r['page'], spill=r['spill'], name_ocr=name_ocr,
                         feat=''.join(t for _, t in sorted(r['cols'].get('feat', []))),
                         unit=unit, unit_src=usrc, rule=rule_txt, rule_strict=rule_strict,
                         work=''.join(t for _, t in sorted(r['cols'].get('work', [])))))

    rows, u_strict, u_cand, r_strict, r_cand = [], [], [], [], []
    for r in recs:
        c = r['code']; u13 = (g13.get(c, {}).get('unit') or '').strip()
        nv, ns = name_verdict(r['name_ocr'], g24.get(c))
        if r['unit'] and u13:
            if r['unit'] == 'm' and u13 in ('m2', 'm3'):
                uj, level = 'OCR上标丢失(待核)', '待核'
            elif r['unit'] == u13:
                uj, level = '一致', '一致'
            else:
                uj = '修订'
                level = '严格' if r['unit_src'] in ('strict', 'multi') else '候选'
            if uj == '修订':
                (u_strict if level == '严格' else u_cand).append(
                    [c, g24.get(c), u13, r['unit'], r['page'], r['unit_src'], level])
        elif r['unit']:
            uj, level = '无2013基线', '-'
        else:
            uj, level = '未识别', '-'
        # v7 修：基线优先取「同码系」广联达 2013 库原文；sjms 的 9 位码表与 02xx 仿古/03xx 安装等不同码系，只在广联达 2013 无此码时兜底
        b = g13.get(c, {}).get('rule') or base.get(c) or ''
        a2, b2 = norm(r['rule']), norm(b)
        if not a2:
            rj, sim = 'OCR未识别', None
        elif not b2:
            rj, sim = '无基线', None
        else:
            sim = round(difflib.SequenceMatcher(None, a2, b2).ratio(), 3)
            rj = '一致' if sim >= 0.95 else '近似' if sim >= 0.85 else '局部修订' if sim >= 0.6 else '重大修订'
        # v6 增：规则文本混入工作内容列的特征（1./2./3. 序号 + 与 work 列重复片段）
        contam = 'N'
        if r['rule'] and r['work']:
            frag = [x for x in re.findall(r'[1-9]\.[^1-9]{2,12}', r['work']) if x[:6] in r['rule']]
            if frag:
                contam = 'Y'
        if rj in ('局部修订', '重大修订'):
            level = '严格' if (r['rule_strict'] == 'Y' and contam == 'N') else '候选'
            (r_strict if level == '严格' else r_cand).append(
                [c, g24.get(c), sim, r['page'], b[:130], r['rule'][:130], rj, level, contam])
        rows.append([c, g24.get(c), r['name_ocr'], nv, round(ns, 3) if ns else None,
                     u13, r['unit'], r['unit_src'], uj, level if uj == '修订' else '-',
                     r['rule'], sim, rj, r['rule_strict'], r['work'],
                     r['page'], r['spill'], '2024', 'gbt2024_ocr_boxes_v7', contam])

    short = re.sub(r'[（(].*', '', book)[:12]
    with open(os.path.join(OUT, short + '_项目.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['项目编码', '项目名称_索引', '项目名称_OCR', '名称判定', '名称相似度',
                    '计量单位_2013基线', '计量单位_OCR', 'unit_src', '单位判定', '单位判定级别',
                    '工程量计算规则_OCR', '规则相似度', '规则判定', '规则来源级别', '工作内容_OCR',
                    '出处页', '跨页续表', 'standard_version', 'source', '规则混入工作内容'])
        w.writerows(rows)
    with open(os.path.join(OUT, short + '_单位修订.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f); w.writerow(['编码', '名称', '2013单位', '2024单位', '页', 'unit_src', '判定级别'])
        w.writerows(u_strict + u_cand)
    with open(os.path.join(OUT, short + '_规则修订.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f); w.writerow(['编码', '名称', '相似度', '页', '2013基线', '2024_OCR', '判定', '级别', '混入工作内容'])
        w.writerows(r_strict + r_cand)

    return dict(book=book, short=short, blocks=len(blocks), pages=len(by_page),
                header_pages=header_pages, n=len(rows),
                u_strict=len(u_strict), u_cand=len(u_cand),
                r_strict=len(r_strict), r_cand=len(r_cand),
                contam=sum(1 for x in rows if x[19] == 'Y'), rows=rows)


results = []
for p in sorted(glob.glob(os.path.join(BOXDIR, '*.blocks.jsonl'))):
    res = run_book(p)
    results.append(res)
    print('%-14s 块%6d 页%4d 表头页%4d 项目%5d 单位(严%3d/候%3d) 规则(严%3d/候%3d) 混入%3d'
          % (res['short'], res['blocks'], res['pages'], res['header_pages'], res['n'],
             res['u_strict'], res['u_cand'], res['r_strict'], res['r_cand'], res['contam']))

tot = dict(n=sum(r['n'] for r in results), us=sum(r['u_strict'] for r in results),
           uc=sum(r['u_cand'] for r in results), rs=sum(r['r_strict'] for r in results),
           rc=sum(r['r_cand'] for r in results), ct=sum(r['contam'] for r in results))

# v5 → v6 对照
cmp_rows = []
for res in results:
    old_p = os.path.join(OLD, res['short'] + '_规则修订.csv')
    ou, orr = 0, 0
    if os.path.exists(old_p):
        for r in csv.DictReader(open(old_p, encoding='utf-8-sig')):
            if r['级别'] == '严格':
                orr += 1
            else:
                ou += 0
        pass
    cmp_rows.append([res['short'], res['n'], res['u_strict'], res['u_cand'],
                     res['r_strict'], res['r_cand'], res['contam']])
with open(os.path.join(OUT, 'v6_汇总.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['册', '项目', '单位修订_严格', '单位修订_候选', '规则修订_严格', '规则修订_候选', '规则混入工作内容'])
    w.writerows(cmp_rows)
    w.writerow(['合计', tot['n'], tot['us'], tot['uc'], tot['rs'], tot['rc'], tot['ct']])

summ = io.StringIO()
summ.write('# 2024 国标九册 坐标版抽取 v6（修列边界 bug 后）\n\n')
summ.write('| 册 | 项目 | 单位修订 严格/候选 | 规则修订 严格/候选 | 规则混入工作内容 |\n|---|---|---|---|---|\n')
for r in cmp_rows:
    summ.write('| %s | %d | %d / %d | %d / %d | %d |\n' % (r[0], r[1], r[2], r[3], r[4], r[5], r[6]))
summ.write('| **合计** | **%d** | **%d / %d** | **%d / %d** | **%d** |\n'
           % (tot['n'], tot['us'], tot['uc'], tot['rs'], tot['rc'], tot['ct']))
open(os.path.join(OUT, 'v6_汇总.md'), 'w', encoding='utf-8').write(summ.getvalue())
print('\nv6 合计：项目 %d，单位修订 严格%d/候选%d，规则修订 严格%d/候选%d，混入 %d'
      % (tot['n'], tot['us'], tot['uc'], tot['rs'], tot['rc'], tot['ct']))
con.close()
