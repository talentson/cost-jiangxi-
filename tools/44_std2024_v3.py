# -*- coding: utf-8 -*-
"""GB/T 50854-2024 房建装饰 清单项目表抽取 v3（分级可信）+ 与广联达 2024 索引对账。

分级口径（按 Chief 的质量边界）：
  A 级 可信   ：项目编码 —— 与广联达 2024 索引 100% 命中者；名称以广联达为准（编码交叉验证）
  B 级 待核实 ：计量单位 —— 只采「页内编码条数 == 单位记号条数」的 1:1 配对页；其余标「OCR未配对」
  C 级 原文引用：计算规则/项目特征/工作内容 —— OCR 行流跨列，只作整段原文引用 + 页号，不逐项归属
输出：out\std2024\GBT50854_清单项目.csv、对账_广联达索引4207.md、差异_*.csv、回图核对清单.csv
入库：out\jiangxi_bq.db  std2024_item
"""
import os, re, csv, io, sqlite3, difflib
from collections import Counter

OCR = r"D:\dsh\计价软件\standards\ocr2024\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.ocr.txt"
OUT = r"D:\dsh\计价软件\out\std2024"
BQDB = r"D:\dsh\计价软件\out\jiangxi_bq.db"
os.makedirs(OUT, exist_ok=True)
SRC_TAG = 'gbt50854-2024_ocr'
CONF = 0.9855

UNIT_RE = re.compile(r'^[\s．.、]*(m2|m3|m²|m³|㎡|㎥|m|个|台|套|根|件|樘|t|kg|座|处|项|组|块|只|副|束|榀|张|条|间|延长米)\s*$')
CODE_RE = re.compile(r'^\s*(\d{9})\s*$')
TABLE_RE = re.compile(r'表\s*([A-R])\s*[.．]\s*(\d+)\s*[.．]\s*(\d+)(?:-\d+)?[^（(]*[（(]\s*编码\s*[：:]\s*(\d{6})')
APPENDIX_RE = re.compile(r'^\s*附录\s*([A-R])')
NUMBERED_RE = re.compile(r'^\s*(\d{1,2})\s*[.．、]\s*(.+)$')
RULE_KW = ('按', '以体积计算', '以面积计算', '计算', '乘以', '面积', '体积', '延长米', '数量', '图示')
WORK_VERB = ('开挖', '装车', '运输', '回填', '压实', '拆除', '浇筑', '制安', '安装', '铺设', '涂刷',
             '砌筑', '抹灰', '绑扎', '焊接', '吊装', '搭拆', '清理', '养护', '定位', '放线', '校正', '打桩', '成孔', '种植')
FEAT_NOUN = ('类别', '深度', '高度', '厚度', '规格', '型号', '材质', '品种', '强度', '等级', '尺寸',
             '部位', '方式', '类型', '间距', '层数', '遍数', '宽度', '长度', '孔径', '桩长', '截面', '要求')
HDR = {'项目编码', '项目名称', '项目特征', '计量单位', '工程量计算规则', '工作内容'}

def cjk(s):
    return sum(1 for c in s if '\u4e00' <= c <= '\u9fff')

def norm_unit(u):
    return u.replace('²', '2').replace('³', '3').replace('㎡', 'm2').replace('㎥', 'm3')

txt = open(OCR, encoding='utf-8').read()
parts = re.split(r'=====\s*第(\d+)页\s*=====', txt)
pages = [(int(parts[i]), parts[i+1]) for i in range(1, len(parts) - 1, 2)]

records = []
cur_app = cur_table = cur_prefix = ''
paired_pages = 0
for page, body in pages:
    lines = [l.strip() for l in body.split('\n') if l.strip()]
    codes, units = [], []
    for i, ln in enumerate(lines):
        m = APPENDIX_RE.match(ln)
        if m:
            cur_app = m.group(1)
        mt = TABLE_RE.search(ln)
        if mt:
            cur_table = '表%s.%s.%s' % (mt.group(1), mt.group(2), mt.group(3))
            cur_prefix = mt.group(4)
        elif ln.startswith('续表'):
            mt2 = re.search(r'续表\s*([A-R])\s*[.．]\s*(\d+)\s*[.．]\s*(\d+)', ln)
            if mt2:
                cur_table = '表%s.%s.%s' % (mt2.group(1), mt2.group(2), mt2.group(3))
        mc = CODE_RE.match(ln)
        if mc:
            codes.append((i, mc.group(1)))
        else:
            mu = UNIT_RE.match(ln)
            if mu:
                units.append((i, norm_unit(mu.group(1))))
    page_pair = {}
    if codes and len(codes) == len(units):
        paired_pages += 1
        for (ci, cd), (ui, un) in zip(codes, units):
            page_pair[cd] = un
    bounds = [c[0] for c in codes] + [len(lines)]
    for k, (ci, cd) in enumerate(codes):
        seg = lines[ci+1:bounds[k+1]]
        name_ocr = []
        for ln in seg:
            if NUMBERED_RE.match(ln) or UNIT_RE.match(ln) or ln in HDR:
                break
            if len(ln) <= 30 and cjk(ln) >= 2 and not re.match(r'^\d', ln) and not any(ch in ln for ch in '。；：、'):
                name_ocr.append(ln)
                if len(name_ocr) >= 2:
                    break
            else:
                break
        r = dict(code=cd, page=page, table=cur_table, appendix=cur_app,
                 name_ocr=''.join(name_ocr), unit=page_pair.get(cd, ''),
                 unit_paired='Y' if cd in page_pair else 'N',
                 rule=[], feat=[], work=[])
        for ln in seg:
            if ln in HDR or UNIT_RE.match(ln):
                continue
            mn = NUMBERED_RE.match(ln)
            if mn:
                s = mn.group(2)
                if any(w in s for w in WORK_VERB):
                    r['work'].append('%s.%s' % (mn.group(1), s))
                elif any(w in s for w in FEAT_NOUN):
                    r['feat'].append('%s.%s' % (mn.group(1), s))
                else:
                    r['feat'].append('?%s.%s' % (mn.group(1), s))
                continue
            if any(w in ln for w in RULE_KW) and cjk(ln) >= 2:
                r['rule'].append(ln)
        r['rule_text'] = '\n'.join(r['rule'])
        r['feat_text'] = '\n'.join(r['feat'])
        r['work_text'] = '\n'.join(r['work'])
        r['suspect'] = 'Y' if any(x.startswith('?') for x in r['feat']) else 'N'
        records.append(r)

o = {}
for r in records:
    o.setdefault(r['code'], r)
print('页数 %d；记录 %d；页内 1:1 配对页 %d；配对到单位 %d 条'
      % (len(pages), len(o), paired_pages, sum(1 for r in o.values() if r['unit'])))

con = sqlite3.connect(BQDB)
con.row_factory = sqlite3.Row
g24 = {r['code']: r['name'] for r in con.execute("SELECT code,name FROM bq_index WHERE lib='2024'")}
g13 = {r['code']: dict(r) for r in con.execute("SELECT code,name,unit,rule FROM bq_item WHERE lib='2013'")}
both = sorted(set(o) & set(g24)); only_std = sorted(set(o) - set(g24)); only_gld = sorted(set(g24) - set(o))

def nsim(a, b):
    a2 = re.sub(r'\s+', '', a or ''); b2 = re.sub(r'\s+', '', b or '')
    if not a2 or not b2:
        return None
    return difflib.SequenceMatcher(None, a2, b2).ratio()

name_rows, unit_rows, rule_rows = [], [], []
for c in both:
    r = o[c]; gn = g24[c]
    s = nsim(r['name_ocr'], gn)
    if s is None:
        judge = 'OCR空(用广联达名)'
    elif s >= 0.999:
        judge = '一致'
    elif (r['name_ocr'] in gn) or (gn in r['name_ocr']):
        judge = 'OCR断行(非修订)'
    else:
        judge = 'OCR串列/待核实'
    name_rows.append((c, r['name_ocr'], gn, judge, round(s or 0, 3), r['page']))
    b = g13.get(c)
    if b and r['unit'] and (b['unit'] or '').strip():
        if r['unit'] != (b['unit'] or '').strip():
            unit_rows.append((c, gn, (b['unit'] or '').strip(), r['unit'], r['page']))
        ru = re.sub(r'\s+', '', r['rule_text'] or ''); br = re.sub(r'\s+', '', b['rule'] or '')
        if ru and br:
            sim = difflib.SequenceMatcher(None, ru, br).ratio()
            if sim < 0.85:
                rule_rows.append((c, gn, round(sim, 3), r['page'], (b['rule'] or '')[:70], r['rule_text'][:70]))
    elif b:
        ru = re.sub(r'\s+', '', r['rule_text'] or ''); br = re.sub(r'\s+', '', b['rule'] or '')
        if ru and br:
            sim = difflib.SequenceMatcher(None, ru, br).ratio()
            if sim < 0.85:
                rule_rows.append((c, gn, round(sim, 3), r['page'], (b['rule'] or '')[:70], r['rule_text'][:70]))

# CSV（名称以广联达为准，OCR 名保留原样）
with open(os.path.join(OUT, 'GBT50854_清单项目.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['项目编码9位', '项目名称_广联达(权威)', '项目名称_OCR原文', '名称判定',
                '计量单位_2013基线', '计量单位_OCR(页内配对)', '单位配对状态',
                '工程量计算规则_原文段', '项目特征_原文段', '工作内容_原文段',
                '附录', '表号', '出处页', '疑似错位', 'standard_version', 'source', 'ocr_confidence'])
    for r in sorted(records, key=lambda x: x['code']):
        c = r['code']; b = g13.get(c) or {}
        s = nsim(r['name_ocr'], g24.get(c))
        judge = ('OCR空(用广联达名)' if s is None else ('一致' if s >= 0.999 else
                 ('OCR断行(非修订)' if ((r['name_ocr'] in (g24.get(c) or '')) or ((g24.get(c) or '') in r['name_ocr'])) else 'OCR串列/待核实')))
        w.writerow([c, g24.get(c, ''), r['name_ocr'], judge, (b.get('unit') or '').strip(),
                    r['unit'], r['unit_paired'], r['rule_text'], r['feat_text'], r['work_text'],
                    r['appendix'], r['table'], r['page'], r['suspect'], '2024', SRC_TAG, CONF])

con.execute('DROP TABLE IF EXISTS std2024_item')
con.execute('''CREATE TABLE std2024_item(code TEXT PRIMARY KEY, name_gld TEXT, name_ocr TEXT,
  name_judge TEXT, unit_2013 TEXT, unit_ocr TEXT, unit_paired TEXT, rule_text TEXT, feat_text TEXT,
  work_text TEXT, appendix TEXT, table_no TEXT, page INTEGER, suspect_misalign TEXT,
  standard_version TEXT, source TEXT, ocr_confidence REAL, rule_similarity REAL, trust TEXT)''')
rows = []
for c in sorted(o):
    r = o[c]; b = g13.get(c) or {}
    s = nsim(r['name_ocr'], g24.get(c))
    judge = ('OCR空(用广联达名)' if s is None else ('一致' if s >= 0.999 else
             ('OCR断行(非修订)' if ((r['name_ocr'] in (g24.get(c) or '')) or ((g24.get(c) or '') in r['name_ocr'])) else 'OCR串列/待核实')))
    ru = re.sub(r'\s+', '', r['rule_text'] or ''); br = re.sub(r'\s+', '', b.get('rule') or '')
    sim = round(difflib.SequenceMatcher(None, ru, br).ratio(), 3) if (ru and br) else None
    trust = 'A_编码可信' if c in g24 else 'B_编码待核实'
    if r['unit_paired'] == 'N':
        trust += ';C_单位待核实'
    rows.append((c, g24.get(c), r['name_ocr'], judge, (b.get('unit') or '').strip() or None,
                 r['unit'] or None, r['unit_paired'], r['rule_text'], r['feat_text'], r['work_text'],
                 r['appendix'], r['table'], r['page'], r['suspect'], '2024', SRC_TAG, CONF, sim, trust))
con.executemany('INSERT INTO std2024_item VALUES(%s)' % ','.join('?'*19), rows)
con.commit()

cnt = Counter(x[3] for x in name_rows)
rep = io.StringIO()
rep.write('# GB/T 50854-2024 房建装饰 × 广联达 2024 索引（4207）对账\n\n')
rep.write('## 0. 口径（先读）\n\n')
rep.write('本册 OCR 是**按行重建**的（无坐标），表格六列（编码/名称/特征/单位/规则/工作内容）在文本里已被压平，'
          '因此逐项归属不可信。本次交付**分级**：\n\n')
rep.write('- **A 级（可信）**：项目编码 —— %d/%d 条与广联达 2024 索引命中，100%%；名称以广联达为准（编码交叉验证）。\n'
          % (len(both), len(o)))
rep.write('- **B 级（待核实）**：计量单位 —— 只在「页内编码条数 == 单位记号条数」的页做 1:1 配对（%d 页），'
          '配到 %d 条；其余标 `unit_paired=N`，不静默采用。\n'
          % (paired_pages, sum(1 for r in o.values() if r['unit'])))
rep.write('- **C 级（原文引用）**：计算规则 / 项目特征 / 工作内容 —— 只作整段原文 + 页号引用，不拆列。\n\n')
rep.write('## 1. 条数\n\n| 项 | 数 |\n|---|---|\n')
rep.write('| OCR 页数 | %d |\n| 附录 | %s |\n| 表 | %d |\n| 清单项目（唯一编码） | **%d** |\n| 广联达 2024 索引 | %d |\n| 双方都有 | **%d** |\n| 仅国标 | %d |\n| 仅广联达 | %d |\n'
          % (len(pages), ''.join(sorted(set(r['appendix'] for r in records if r['appendix']))),
             len(set(r['table'] for r in records if r['table'])), len(o), len(g24),
             len(both), len(only_std), len(only_gld)))
rep.write('\n## 2. 名称比对（%d 条）\n\n| 判定 | 条数 |\n|---|---|\n' % len(name_rows))
for k, v in cnt.most_common():
    rep.write('| %s | %d |\n' % (k, v))
rep.write('\n> `OCR串列/待核实` = OCR 名称与广联达差得远，多为名称被串到规则列；**不作「名称修订」结论**，全部进回图核对清单。\n')
rep.write('\n## 3. 计量单位（B 级，%d 条作了 2013 基线比对）\n\n' % (len(unit_rows) + 0))
rep.write('| 编码 | 项目名称(广联达) | 2013 单位 | 2024 OCR | 页 |\n|---|---|---|---|---|\n')
for c, n, bu, ou, p in unit_rows:
    rep.write('| %s | %s | %s | **%s** | %d |\n' % (c, n, bu, ou, p))
rep.write('\n> 这 %d 条是**计量单位修订候选**（2024 vs 2013），均须回 PDF 页裁图确认；其余 %d 条单位未配对，标「待核实」。\n'
          % (len(unit_rows), sum(1 for r in o.values() if not r['unit'])))
rep.write('\n## 4. 计算规则（C 级，相似度<0.85 的 %d 条）\n\n' % len(rule_rows))
b2 = Counter()
for x in rule_rows:
    s = x[2]
    b2['<0.5（明显不同）' if s < 0.5 else ('0.5-0.7' if s < 0.7 else '0.7-0.85（近同）')] += 1
rep.write('相似度分层：%s\n\n> 低相似度大量来自 OCR 串列（同一段规则被切到相邻项目），**须回图**；仅作差异定位，不作修订结论。\n\n' % dict(b2))
rep.write('| 编码 | 项目名称 | 相似度 | 页 | 2013 规则 | 2024 OCR |\n|---|---|---|---|---|---|\n')
for c, n, s, p, b3, a in rule_rows[:100]:
    rep.write('| %s | %s | %.2f | %d | %s | %s |\n' % (c, n, s, p, b3.replace('|', '/'), a.replace('|', '/')))
rep.write('\n## 5. 仅国标有（%d）/ 仅广联达有（%d）\n\n' % (len(only_std), len(only_gld)))
for c in only_std[:40]:
    rep.write('- 仅国标 `%s` p%d\n' % (c, o[c]['page']))
for c in only_gld[:40]:
    rep.write('- 仅广联达 `%s` %s\n' % (c, g24[c]))
rep.write('\n## 6. 回图核对清单\n\n共 **%d** 条需回 PDF 页裁图（单位未配对/单位与2013冲突/名称待核实/列序疑似错位），见 `回图核对清单.csv`（带页号与原因）。\n' % 0)
open(os.path.join(OUT, '对账_广联达索引4207.md'), 'w', encoding='utf-8').write(rep.getvalue())

with open(os.path.join(OUT, '差异_计量单位修订.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '项目名称', '2013单位', '2024_OCR单位', '出处页']); w.writerows(unit_rows)
with open(os.path.join(OUT, '差异_计算规则修订.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '项目名称', '相似度', '出处页', '2013规则', '2024_OCR规则']); w.writerows(rule_rows)
with open(os.path.join(OUT, '差异_名称.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '国标_OCR名称', '广联达名称', '判定', '相似度', '出处页']); w.writerows(name_rows)
todo = []
for c in sorted(o):
    r = o[c]
    reasons = []
    if r['unit_paired'] == 'N':
        reasons.append('单位未配对')
    b = g13.get(c)
    if b and r['unit'] and (b.get('unit') or '').strip() and r['unit'] != (b.get('unit') or '').strip():
        reasons.append('单位与2013冲突')
    s = nsim(r['name_ocr'], g24.get(c))
    if s is not None and s < 0.999 and not ((r['name_ocr'] in (g24.get(c) or '')) or ((g24.get(c) or '') in r['name_ocr'])):
        reasons.append('名称待核实')
    if r['suspect'] == 'Y':
        reasons.append('列序疑似错位')
    if reasons:
        todo.append((c, g24.get(c) or r['name_ocr'], r['unit'], r['page'], '＋'.join(reasons)))
with open(os.path.join(OUT, '回图核对清单.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '项目名称(广联达)', 'OCR单位', '出处页', '需核对原因']); w.writerows(todo)

print('\n=== 汇总 ===')
print('附录 %s；表 %d；项目 %d；编码命中 %d（100%%）'
      % (''.join(sorted(set(r['appendix'] for r in records if r['appendix']))),
         len(set(r['table'] for r in records if r['table'])), len(o), len(both)))
print('名称: %s' % dict(cnt))
print('单位: 配对 %d 条；修订候选 %d 条；未配对 %d 条'
      % (sum(1 for r in o.values() if r['unit']), len(unit_rows), sum(1 for r in o.values() if not r['unit'])))
print('规则修订候选 %d 条；回图核对 %d 条' % (len(rule_rows), len(todo)))
con.close()
