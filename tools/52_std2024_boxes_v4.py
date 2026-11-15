# -*- coding: utf-8 -*-
"""GB/T 50854-2024 房建装饰 v4（坐标版，行窗=相邻编码 y 中点）+ 两级单位判定 + 逐项规则 diff。

v4 修正（v3 诊断：规则串到下一行）：
 - 行窗不再用固定偏移，而用「相邻编码块 y 的中点」切行（表格行天然等分）
 - 每页首个编码只用 40px 上边距，其上块归上一页最后一行（跨页续表）
 - 过滤页眉页脚噪声（浏览专用/住房城乡建设部/页码/续表标题）
"""
import os, re, csv, json, io, sqlite3, difflib
from collections import Counter, defaultdict

BOXES = r"D:\dsh\计价软件\standards\ocr2024_boxes\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.blocks.jsonl"
OUT = r"D:\dsh\计价软件\out\std2024"
BQDB = r"D:\dsh\计价软件\out\jiangxi_bq.db"
SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
os.makedirs(OUT, exist_ok=True)
SRC_TAG = 'gbt50854-2024_ocr_boxes'

HDR_NAMES = {'项目编码': 'code', '项目名称': 'name', '项目特征': 'feat',
             '计量单位': 'unit', '工程量计算规则': 'rule', '工作内容': 'work'}
DEF_X = {'code': (150, 330), 'name': (330, 505), 'feat': (505, 762),
         'unit': (762, 900), 'rule': (900, 1160), 'work': (1160, 1470)}
CODE_RE = re.compile(r'^\s*(\d{9})\s*$')
UNIT_RE = re.compile(r'^(m2|m3|m²|m³|㎡|㎥|m|个|台|套|根|件|樘|t|kg|座|处|项|组|块|只|副|束|榀|张|条|间|延长米)$')
NOISE = ('浏览专用', '住房城乡建设部', '信息公开', '续表', '项目编码', '项目名称', '项目特征',
         '计量单位', '工程量计算规则', '工作内容')

def norm_unit(u):
    return u.replace('²', '2').replace('³', '3').replace('㎡', 'm2').replace('㎥', 'm3').strip()

def is_noise(t):
    return (not t) or any(n in t for n in NOISE) or re.fullmatch(r'[·\d\-—]+', t) is not None

blocks = [json.loads(l) for l in open(BOXES, encoding='utf-8') if l.strip()]
by_page = defaultdict(list)
for b in blocks:
    by_page[b['page']].append(b)
for p in by_page:
    by_page[p].sort(key=lambda b: (b['y0'], b['x0']))

def col_bounds(hdr):
    cols = {}
    for b in hdr:
        t = b['text'].replace(' ', '')
        for k, v in HDR_NAMES.items():
            if k in t:
                cols[v] = (b['x0'] + b['x1']) / 2
    if len(cols) < 5:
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

def col_of(b, bounds):
    cx = (b['x0'] + b['x1']) / 2
    for k, (lo, hi) in bounds.items():
        if lo <= cx < hi:
            return k
    return None

items, prev_last = [], None
for page in sorted(by_page):
    bs = by_page[page]
    hdr = [b for b in bs if any(k in b['text'].replace(' ', '') for k in ('项目编码', '计量单位', '工程量计算规则'))]
    bounds = col_bounds(hdr)
    hy = min((b['y0'] for b in hdr), default=0)
    body = [b for b in bs if b['y0'] > hy + 4] if hdr else bs
    codes = sorted([b for b in body if col_of(b, bounds) == 'code' and CODE_RE.match(b['text'])],
                   key=lambda b: b['y0'])
    ys = [c['y0'] for c in codes]
    # 行窗：中点切分；首行上边 -40，末行下边 +200
    windows = []
    for i, y in enumerate(ys):
        lo = y - 40 if i == 0 else (ys[i-1] + y) / 2
        hi = (y + ys[i+1]) / 2 if i + 1 < len(ys) else y + 200
        windows.append((lo, hi))
    if prev_last is not None and codes:
        for b in body:
            if b['y0'] < windows[0][0]:
                k = col_of(b, bounds)
                if k and k != 'code' and not is_noise(b['text'].strip()):
                    prev_last['cols'][k].append(b['text'].strip())
                    prev_last['spill'] = 'Y'
    for i, cb in enumerate(codes):
        lo, hi = windows[i]
        row = dict(code=cb['text'].strip(), page=page, code_y=cb['y0'], cols=defaultdict(list), spill='N')
        for b in body:
            if b is cb or not (lo <= b['y0'] < hi):
                continue
            t = b['text'].strip()
            if is_noise(t):
                continue
            k = col_of(b, bounds)
            if k and k != 'code':
                if k == 'unit' and not UNIT_RE.match(t):
                    continue
                row['cols'][k].append(t)
        items.append(row)
        prev_last = row

unit_blocks = defaultdict(list)
for page, bs in by_page.items():
    for b in bs:
        if UNIT_RE.match(b['text'].strip()):
            unit_blocks[page].append((b['y0'], norm_unit(b['text'].strip())))

best = {}
for r in items:
    sc = sum(len(''.join(r['cols'].get(k, []))) for k in ('name', 'feat', 'unit', 'rule', 'work'))
    if r['code'] not in best or sc > best[r['code']][0]:
        best[r['code']] = (sc, r)

recs = []
for code, (sc, r) in sorted(best.items()):
    ub = [u for u in r['cols'].get('unit', []) if u.strip()]
    if len(ub) == 1:
        unit, usrc = norm_unit(ub[0]), 'strict'
    elif len(ub) > 1:
        unit, usrc = norm_unit(ub[0]), 'multi'
    else:
        # 合并单元格：单位块可能落在本行窗口下方（跨越数行），先找 ±(60, 下一个编码 y+60) 内的块
        nxt = 99999
        cand_merge = [(y, u) for (y, u) in unit_blocks.get(r['page'], [])
                      if r['code_y'] - 60 <= y <= nxt + 60]
        cand_fill = [(y, u) for (y, u) in unit_blocks.get(r['page'], []) if y <= r['code_y'] + 30]
        if cand_merge:
            unit, usrc = cand_merge[0][1], 'merge'
        elif cand_fill:
            unit, usrc = cand_fill[-1][1], 'fill'
        else:
            unit, usrc = '', ''
    recs.append(dict(code=code, page=r['page'], spill=r['spill'],
                     name='\n'.join(r['cols'].get('name', [])),
                     feat='\n'.join(r['cols'].get('feat', [])),
                     unit=unit, unit_src=usrc,
                     rule='\n'.join(r['cols'].get('rule', [])),
                     work='\n'.join(r['cols'].get('work', []))))
print('记录 %d；单位 strict %d / multi %d / fill %d / 无 %d；规则非空 %d'
      % (len(recs), sum(1 for r in recs if r['unit_src'] == 'strict'),
         sum(1 for r in recs if r['unit_src'] == 'multi'),
         sum(1 for r in recs if r['unit_src'] == 'fill'),
         sum(1 for r in recs if not r['unit_src']), sum(1 for r in recs if r['rule'])))

con = sqlite3.connect(BQDB)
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

def norm(s):
    s = re.sub(r'\s+', '', s or '')
    return re.sub(r'[，。；：、（）()\[\]【】,.;:!?—“”"\'’]', '', s)

unit_rows, rule_rows = [], []
uj, rj = Counter(), Counter()
for r in recs:
    c = r['code']; u13 = (g13.get(c, {}).get('unit') or '').strip()
    if r['unit'] and u13:
        if r['unit'] == 'm' and u13 in ('m2', 'm3'):
            r['unit_judge'] = 'OCR上标丢失(待核)'
        else:
            j = '一致' if r['unit'] == u13 else '修订'
            r['unit_judge'] = '%s(%s)' % (j, r['unit_src'])
            if j == '修订':
                unit_rows.append([c, g24.get(c), u13, r['unit'], r['page'], r['unit_src']])
    elif r['unit']:
        r['unit_judge'] = '无2013基线(%s)' % r['unit_src']
    else:
        r['unit_judge'] = '未识别'
    uj[r['unit_judge']] += 1
    b = base.get(c) or g13.get(c, {}).get('rule') or ''
    a2, b2 = norm(r['rule']), norm(b)
    if not a2:
        r['rule_sim'], r['rule_judge'] = None, 'OCR未识别'
    elif not b2:
        r['rule_sim'], r['rule_judge'] = None, '无基线'
    else:
        s = difflib.SequenceMatcher(None, a2, b2).ratio()
        r['rule_sim'] = round(s, 3)
        r['rule_judge'] = ('一致' if s >= 0.95 else '近似' if s >= 0.85 else
                           '局部修订' if s >= 0.6 else '重大修订')
        if s < 0.85:
            rule_rows.append([c, g24.get(c), round(s, 3), r['page'], b[:130], r['rule'][:130], r['rule_judge']])
    rj[r['rule_judge']] += 1

with open(os.path.join(OUT, 'GBT50854_清单项目_六列.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['项目编码', '项目名称_广联达', '项目名称_OCR', '项目特征_OCR', '计量单位_2024',
                '单位来源', '单位判定', '工程量计算规则_2024', '规则相似度', '规则判定',
                '工作内容_OCR', '出处页', '跨页续表', 'standard_version', 'source'])
    for r in recs:
        w.writerow([r['code'], g24.get(r['code'], ''), r['name'], r['feat'], r['unit'], r['unit_src'],
                    r['unit_judge'], r['rule'], r.get('rule_sim'), r['rule_judge'], r['work'],
                    r['page'], r['spill'], '2024', SRC_TAG])
with open(os.path.join(OUT, '判定_计量单位修订.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '项目名称', '2013单位', '2024单位', '出处页', '单位来源']); w.writerows(unit_rows)
with open(os.path.join(OUT, '判定_计算规则修订.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '项目名称', '相似度', '出处页', '基线规则', '2024规则', '判定']); w.writerows(rule_rows)

con.execute('DROP TABLE IF EXISTS std2024_item')
con.execute('''CREATE TABLE std2024_item(code TEXT PRIMARY KEY, name_gld TEXT, name_ocr TEXT,
  feat_ocr TEXT, unit_ocr TEXT, unit_src TEXT, unit_judge TEXT, unit_2013 TEXT, rule_ocr TEXT,
  rule_sim REAL, rule_judge TEXT, work_ocr TEXT, page INTEGER, spill TEXT, standard_version TEXT,
  source TEXT, ocr_confidence REAL, trust TEXT)''')
rows = []
for r in recs:
    t = 'A_编码可信'
    if r['unit_judge'] == '未识别':
        t += ';B_单位未识别'
    elif r['unit_src'] == 'fill':
        t += ';B_单位推定'
    if r['rule_judge'] in ('OCR未识别', '无基线'):
        t += ';C_规则未判定'
    rows.append((r['code'], g24.get(r['code']), r['name'], r['feat'], r['unit'] or None, r['unit_src'] or None,
                 r['unit_judge'], (g13.get(r['code'], {}).get('unit') or '').strip() or None, r['rule'],
                 r.get('rule_sim'), r['rule_judge'], r['work'], r['page'], r['spill'], '2024', SRC_TAG,
                 0.9855, t))
con.executemany('INSERT INTO std2024_item VALUES(%s)' % ','.join('?'*18), rows)
con.commit()

rep = io.StringIO()
rep.write('# GB/T 50854-2024 房建装饰 × 广联达 2024 索引 — 坐标版逐项判定（v4）\n\n')
rep.write('- 坐标块 %d / 108 页；还原 **%d 条**（跨页续表 %d 条）；行窗=相邻编码 y 中点\n'
          % (len(blocks), len(recs), sum(1 for r in recs if r['spill'] == 'Y')))
rep.write('- 编码命中广联达 2024 索引 **%d/%d**\n\n' % (sum(1 for r in recs if r['code'] in g24), len(recs)))
rep.write('## 1. 计量单位（两级）\n\n| 判定 | 条数 |\n|---|---|\n')
for k, v in uj.most_common():
    rep.write('| %s | %d |\n' % (k, v))
rep.write('\n修订 **%d 条**（strict/multi/fill 分级）→ `判定_计量单位修订.csv`\n' % len(unit_rows))
rep.write('\n## 2. 计算规则（逐项 diff）\n\n基线 %d 条（sjms 清单计算规则 + std13 13清单项目）。\n\n| 判定 | 条数 |\n|---|---|\n' % len(base))
for k, v in rj.most_common():
    rep.write('| %s | %d |\n' % (k, v))
rep.write('\n修订(<0.85) **%d 条** → `判定_计算规则修订.csv`\n' % len(rule_rows))
rep.write('\n## 3. 单位修订明细（%d）\n\n| 编码 | 名称 | 2013 | 2024 | 页 | 来源 |\n|---|---|---|---|---|---|\n' % len(unit_rows))
for x in unit_rows[:160]:
    rep.write('| %s | %s | %s | **%s** | %s | %s |\n' % tuple(x[:6]))
rep.write('\n## 4. 规则修订明细（<0.85，%d 条前 160）\n\n| 编码 | 名称 | 相似度 | 页 | 基线 | 2024 |\n|---|---|---|---|---|---|\n' % len(rule_rows))
for x in rule_rows[:160]:
    rep.write('| %s | %s | %.3f | %s | %s | %s |\n' % (x[0], x[1], x[2], x[3],
              x[4].replace('|', '/').replace('\n', ' ')[:90], x[5].replace('|', '/').replace('\n', ' ')[:90]))
open(os.path.join(OUT, '对账_广联达索引4207.md'), 'w', encoding='utf-8').write(rep.getvalue())
print('\n单位:', dict(uj))
print('规则:', dict(rj))
print('单位修订 %d；规则修订 %d' % (len(unit_rows), len(rule_rows)))
con.close()
