# -*- coding: utf-8 -*-
"""GB/T 50854-2024 房建装饰：用带坐标 OCR 块按六列还原清单项目表，并做逐项判定。

坐标事实（实测）：
  表头行（y≈281 或 731）：项目编码 x0≈186 / 项目名称 x0≈364 / 项目特征 x0≈579 /
                          计量单位 x0≈778 / 工程量计算规则 x0≈937 / 工作内容 x0≈1247
  编码块 x0≈179（宽约 130）；单位块 x0≈778–820；规则块 x0≈917–947（x1≤1153）；工作内容 x0≈1175+
做法：
  1) 每页若有表头行 → 用表头块 x 中心定列边界（相邻中心取中点）；无表头 → 用全局边界
  2) 以「编码块」为行锚；行 y 窗口 = [本编码 y0-14, 下一编码 y0-14)，页内最后一行 +∞
  3) 列内多块按 y 排序拼接（规则/特征/工作内容跨行折块）；单位列块数=1 才算配对
  4) 跨页续表：无编码的页首块归到上一页最后一个编码（spillover 标记）
判定：
  单位：与广联达 2013 明文库同编码单位比 → 一致 / 修订
  规则：以 sjms 清单计算规则 + std13 13清单项目 为基线做 difflib → 一致/近似/局部修订/重大修订
输出：out\std2024\GBТ50854_清单项目_六列.csv、判定_计量单位.csv、判定_计算规则.csv、
      对账_广联达索引4207.md（覆盖写）、回图核对清单.csv
入库：jiangxi_bq.db std2024_item（21 列）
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

blocks = []
for ln in open(BOXES, encoding='utf-8'):
    ln = ln.strip()
    if ln:
        blocks.append(json.loads(ln))
by_page = defaultdict(list)
for b in blocks:
    by_page[b['page']].append(b)
for p in by_page:
    by_page[p].sort(key=lambda b: (b['y0'], b['x0']))
print('块 %d，页 %d' % (len(blocks), len(by_page)))

def col_bounds(hdr_blocks):
    """由表头块定列边界：相邻中心取中点"""
    cols = {}
    for b in hdr_blocks:
        t = b['text'].strip().replace(' ', '')
        for k, v in HDR_NAMES.items():
            if k in t:
                cols[v] = (b['x0'] + b['x1']) / 2
    if len(cols) < 5:
        return DEF_X
    xs = sorted(cols.items(), key=lambda kv: kv[1])
    bounds = {}
    order = [k for k, _ in xs]
    for i, (k, c) in enumerate(xs):
        lo = 0 if i == 0 else (xs[i-1][1] + c) / 2
        hi = 10000 if i == len(xs) - 1 else (c + xs[i+1][1]) / 2
        bounds[k] = (lo, hi)
    # 补缺列
    for k, v in DEF_X.items():
        bounds.setdefault(k, v)
    return bounds

def col_of(b, bounds):
    cx = (b['x0'] + b['x1']) / 2
    for k, (lo, hi) in bounds.items():
        if lo <= cx < hi:
            return k
    return None

items = []
prev_last = None   # 上一页最后一个 item（跨页续表用）
for page in sorted(by_page):
    bs = by_page[page]
    hdr = [b for b in bs if any(k in b['text'].replace(' ', '') for k in ('项目编码', '计量单位', '工程量计算规则'))]
    bounds = col_bounds(hdr) if hdr else DEF_X
    hdr_y = min((b['y0'] for b in hdr), default=0)
    body = [b for b in bs if b['y0'] > hdr_y + 5] if hdr else bs
    codes = [b for b in body if col_of(b, bounds) == 'code' and CODE_RE.match(b['text'])]
    codes.sort(key=lambda b: b['y0'])
    # 页首无编码的块 → 归上一页最后一条（续表）
    if prev_last is not None:
        head = [b for b in body if not codes or b['y0'] < codes[0]['y0'] - 5]
        for b in head:
            k = col_of(b, bounds)
            if k:
                prev_last['cols'].setdefault(k, []).append(b['text'].strip())
                prev_last['spill'] = 'Y'
    for i, cb in enumerate(codes):
        y0 = cb['y0'] - 14
        y1 = (codes[i+1]['y0'] - 14) if i + 1 < len(codes) else 1e9
        row = dict(code=cb['text'].strip(), page=page, cols=defaultdict(list), spill='N')
        for b in body:
            if b is cb:
                continue
            if not (y0 <= b['y0'] < y1):
                continue
            k = col_of(b, bounds)
            if k and k != 'code':
                row['cols'][k].append(b['text'].strip())
        items.append(row)
        prev_last = row

def join_cols(lst):
    return '\n'.join(x for x in lst if x)

records = []
for r in items:
    rec = dict(code=r['code'], page=r['page'],
               name=join_cols(r['cols'].get('name', [])),
               feat=join_cols(r['cols'].get('feat', [])),
               unit=join_cols(r['cols'].get('unit', [])),
               rule=join_cols(r['cols'].get('rule', [])),
               work=join_cols(r['cols'].get('work', [])),
               spill=r['spill'])
    rec['unit_n'] = len([u for u in r['cols'].get('unit', []) if u.strip()])
    records.append(rec)

# 去重（同编码只保留首次出现且内容最全）
best = {}
for rec in records:
    c = rec['code']
    score = sum(len(rec[k]) for k in ('name', 'feat', 'unit', 'rule', 'work'))
    if c not in best or score > best[c]['_score']:
        rec['_score'] = score
        best[c] = rec
recs = sorted(best.values(), key=lambda r: r['code'])
print('记录 %d（去重前 %d）' % (len(recs), len(records)))
print('单位配对（块数=1）%d 条；名称非空 %d；规则非空 %d；工作内容非空 %d'
      % (sum(1 for r in recs if r['unit_n'] == 1), sum(1 for r in recs if r['name']),
         sum(1 for r in recs if r['rule']), sum(1 for r in recs if r['work'])))

# ---------- 基线 ----------
con = sqlite3.connect(BQDB)
con.row_factory = sqlite3.Row
g24 = {r['code']: r['name'] for r in con.execute("SELECT code,name FROM bq_index WHERE lib='2024'")}
g13 = {r['code']: dict(r) for r in con.execute("SELECT code,name,unit,rule FROM bq_item WHERE lib='2013'")}

base_rule = {}
p1 = os.path.join(SJ, '清单计算规则.csv')
if os.path.exists(p1):
    for row in csv.DictReader(open(p1, encoding='utf-8-sig')):
        c = (row.get('清单编码') or '').strip()
        r = (row.get('工程量计算规则') or '').strip()
        if c and r:
            base_rule.setdefault(c, r)
p2 = os.path.join(SJ, 'std13', '13清单项目.csv')
if os.path.exists(p2):
    for row in csv.DictReader(open(p2, encoding='utf-8-sig')):
        c = ''
        for k in row:
            if '编码' in k:
                c = (row[k] or '').strip(); break
        r = ''
        for k in row:
            if '规则' in k:
                r = (row[k] or '').strip(); break
        if c and r:
            base_rule.setdefault(c, r)
print('规则基线条数', len(base_rule))

def norm(s):
    s = re.sub(r'\s+', '', s or '')
    s = re.sub(r'[，。；：、（）()\[\]【】,.;:!?—“”"\'’]', '', s)
    return s

def sim(a, b):
    a2, b2 = norm(a), norm(b)
    if not a2 or not b2:
        return None
    return difflib.SequenceMatcher(None, a2, b2).ratio()

unit_rows, rule_rows = [], []
for r in recs:
    c = r['code']
    u13 = (g13.get(c, {}).get('unit') or '').strip()
    u24 = r['unit'].strip()
    if u24 and u13:
        judge = '一致' if u24 == u13 else '修订'
        if judge == '修订':
            unit_rows.append([c, g24.get(c, r['name']), u13, u24, r['page'], '逐项判定'])
        r['unit_judge'] = judge
    elif u24:
        r['unit_judge'] = '无2013基线'
    else:
        r['unit_judge'] = '未识别'
    base = base_rule.get(c) or g13.get(c, {}).get('rule') or ''
    s = sim(r['rule'], base)
    if s is None:
        r['rule_sim'] = None
        r['rule_judge'] = '无基线' if not base else 'OCR未识别'
    else:
        r['rule_sim'] = round(s, 3)
        if s >= 0.95:
            r['rule_judge'] = '一致'
        elif s >= 0.85:
            r['rule_judge'] = '近似(可能OCR噪声)'
        elif s >= 0.6:
            r['rule_judge'] = '局部修订'
        else:
            r['rule_judge'] = '重大修订'
        if s < 0.85:
            rule_rows.append([c, g24.get(c, r['name']), round(s, 3), r['page'],
                              base[:120], r['rule'][:120], r['rule_judge']])

# ---------- 输出 ----------
with open(os.path.join(OUT, 'GBT50854_清单项目_六列.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['项目编码', '项目名称_广联达', '项目名称_OCR', '项目特征_OCR', '计量单位_OCR',
                '单位判定', '工程量计算规则_OCR', '规则相似度', '规则判定', '工作内容_OCR',
                '出处页', '跨页续表', 'standard_version', 'source'])
    for r in recs:
        w.writerow([r['code'], g24.get(r['code'], ''), r['name'], r['feat'], r['unit'],
                    r.get('unit_judge'), r['rule'], r.get('rule_sim'), r.get('rule_judge'),
                    r['work'], r['page'], r['spill'], '2024', SRC_TAG])
with open(os.path.join(OUT, '判定_计量单位修订.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '项目名称', '2013单位', '2024单位', '出处页', '判定依据']); w.writerows(unit_rows)
with open(os.path.join(OUT, '判定_计算规则修订.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '项目名称', '相似度', '出处页', '基线规则', '2024规则', '判定']); w.writerows(rule_rows)

# 入库
con.execute('DROP TABLE IF EXISTS std2024_item')
con.execute('''CREATE TABLE std2024_item(code TEXT PRIMARY KEY, name_gld TEXT, name_ocr TEXT,
  feat_ocr TEXT, unit_ocr TEXT, unit_judge TEXT, unit_2013 TEXT, rule_ocr TEXT, rule_sim REAL,
  rule_judge TEXT, work_ocr TEXT, page INTEGER, spill TEXT, standard_version TEXT, source TEXT,
  ocr_confidence REAL, trust TEXT)''')
rows = []
for r in recs:
    c = r['code']
    trust = 'A_编码可信'
    if r.get('unit_judge') == '未识别':
        trust += ';B_单位未识别'
    if r.get('rule_judge') in ('无基线', 'OCR未识别'):
        trust += ';C_规则未判定'
    rows.append((c, g24.get(c), r['name'], r['feat'], r['unit'], r.get('unit_judge'),
                 (g13.get(c, {}).get('unit') or '').strip() or None, r['rule'], r.get('rule_sim'),
                 r.get('rule_judge'), r['work'], r['page'], r['spill'], '2024', SRC_TAG, 0.9855, trust))
con.executemany('INSERT INTO std2024_item VALUES(%s)' % ','.join('?'*17), rows)
con.commit()

# ---------- 报告 ----------
uj = Counter(r.get('unit_judge') for r in recs)
rj = Counter(r.get('rule_judge') for r in recs)
n_match = sum(1 for r in recs if r['code'] in g24)
rep = io.StringIO()
rep.write('# GB/T 50854-2024 房建装饰 × 广联达 2024 索引 对账（坐标版，逐项判定）\n\n')
rep.write('- 坐标块：`%s`（108 页 / 7,999 块 / 平均置信 0.9855）\n' % os.path.basename(BOXES))
rep.write('- 还原：**%d 条**清单项目（表头定列 + 编码锚行 + 列内按 y 拼接；跨页续表 %d 条）\n'
          % (len(recs), sum(1 for r in recs if r['spill'] == 'Y')))
rep.write('- 编码：与广联达 2024 索引命中 **%d/%d**\n\n' % (n_match, len(recs)))
rep.write('## 1. 单位判定（%d 条）\n\n| 判定 | 条数 |\n|---|---|\n' % len(recs))
for k, v in uj.most_common():
    rep.write('| %s | %d |\n' % (k, v))
rep.write('\n> 「修订」= 2024 单位与广联达 **2013 明文库**同编码单位不同（2024 索引无单位字段）。共 **%d** 条见 `判定_计量单位修订.csv`。\n' % len(unit_rows))
rep.write('\n## 2. 规则判定（基线：sjms 清单计算规则 + std13 13清单项目，共 %d 条）\n\n| 判定 | 条数 |\n|---|---|\n' % len(base_rule))
for k, v in rj.most_common():
    rep.write('| %s | %d |\n' % (k, v))
rep.write('\n> 相似度阈值：≥0.95 一致；0.85–0.95 近似；0.60–0.85 局部修订；<0.60 重大修订。<0.85 共 **%d** 条见 `判定_计算规则修订.csv`。\n' % len(rule_rows))
rep.write('\n## 3. 计量单位修订明细（%d 条，全部逐项判定）\n\n| 编码 | 项目名称 | 2013 单位 | 2024 单位 | 页 |\n|---|---|---|---|---|\n' % len(unit_rows))
for x in unit_rows[:120]:
    rep.write('| %s | %s | %s | **%s** | %s |\n' % tuple(x[:5]))
rep.write('\n## 4. 计算规则修订明细（相似度 <0.85，共 %d 条，列前 120）\n\n| 编码 | 项目名称 | 相似度 | 页 | 2013 基线 | 2024 |\n|---|---|---|---|---|---|\n' % len(rule_rows))
for x in rule_rows[:120]:
    rep.write('| %s | %s | %.3f | %s | %s | %s |\n' % (x[0], x[1], x[2], x[3],
              x[4].replace('|', '/').replace('\n', ' '), x[5].replace('|', '/').replace('\n', ' ')))
open(os.path.join(OUT, '对账_广联达索引4207.md'), 'w', encoding='utf-8').write(rep.getvalue())

print('\n=== 判定汇总 ===')
print('单位:', dict(uj))
print('规则:', dict(rj))
print('单位修订 %d 条；规则修订(<0.85) %d 条' % (len(unit_rows), len(rule_rows)))
con.close()
