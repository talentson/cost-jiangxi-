# -*- coding: utf-8 -*-
"""GB/T 50854-2024 房建装饰：从 OCR 文本抽「附录 A–R 清单项目表」并与广联达索引对账。

输入：standards\ocr2024\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.ocr.txt（108 页，带 ===== 第N页 =====）
输出：out\std2024\GBT50854_清单项目.csv
      out\std2024\对账_广联达索引4207.md
      out\std2024\差异_计量单位修订.csv
      out\std2024\差异_计算规则修订.csv
      并写入 out\jiangxi_bq.db 的 std2024_item 表
口径：OCR 按行重建、列序会错位 → 编码/单位一律带「待核实」标记，名称/规则整段引用并保留页号。
"""
import os, re, csv, io, sqlite3, difflib, json
from collections import Counter, defaultdict

OCR = r"D:\dsh\计价软件\standards\ocr2024\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.ocr.txt"
OUT = r"D:\dsh\计价软件\out\std2024"
BQDB = r"D:\dsh\计价软件\out\jiangxi_bq.db"
os.makedirs(OUT, exist_ok=True)

SRC_TAG = 'gbt50854-2024_ocr'
CONF = 0.9855   # 单册平均置信（_ocr_stats_rapid.json）；逐页置信无，统一用册级并标注

txt = open(OCR, encoding='utf-8').read()
parts = re.split(r'=====\s*第(\d+)页\s*=====', txt)
pages = []
for i in range(1, len(parts) - 1, 2):
    pages.append((int(parts[i]), parts[i+1]))
print('页数:', len(pages))

UNIT_SET = {'m', 'm2', 'm3', 'm²', 'm³', '㎡', '㎥', '个', '台', '套', '根', '件', '樘', 't', 'kg',
            '座', '处', '项', '组', '块', '只', '副', '束', '榀', '张', '条', '间', '延长米', 'm/根',
            'm2/m', '根/座', '台班', 'km', 'm3/m'}
UNIT_RE = re.compile(r'^[\s．.、]*(m2|m3|m²|m³|㎡|㎥|m|个|台|套|根|件|樘|t|kg|座|处|项|组|块|只|副|束|榀|张|条|间|延长米)\s*$')
CODE_RE = re.compile(r'^\s*(\d{9})\s*$')
TABLE_RE = re.compile(r'表\s*([A-R])\s*[.．]\s*(\d+)\s*[.．]\s*(\d+)\s*[（(]\s*编码\s*[：:]\s*(\d{6})')
APPENDIX_RE = re.compile(r'^\s*附录\s*([A-R])')
NUMBERED_RE = re.compile(r'^\s*(\d{1,2})\s*[.．、]\s*(.+)$')
RULE_KW = ('按', '以体积计算', '以面积计算', '计算', '乘以', '面积', '体积', '延长米', '数量', '图示')
WORK_VERB = ('开挖', '装车', '运输', '回填', '压实', '拆除', '浇筑', '制安', '安装', '铺设', '涂刷',
             '砌筑', '抹灰', '绑扎', '焊接', '吊装', '搭拆', '清理', '养护', '定位', '放线', '校正')
FEAT_NOUN = ('类别', '深度', '高度', '厚度', '规格', '型号', '材质', '品种', '强度', '等级', '尺寸',
             '部位', '方式', '类型', '间距', '层数', '遍数', '宽度', '长度', '孔径', '桩长', '截面')

def cjk(s):
    return sum(1 for c in s if '\u4e00' <= c <= '\u9fff')

records = []
cur_app = ''
cur_table = ''
cur_prefix = ''
buf = None
suspect_tables = set()

def flush():
    global buf
    if buf and buf['code']:
        records.append(buf)
    buf = None

for page, body in pages:
    lines = [l.strip() for l in body.split('\n') if l.strip()]
    for ln in lines:
        m = APPENDIX_RE.match(ln)
        if m:
            cur_app = m.group(1)
            continue
        mt = TABLE_RE.search(ln)
        if mt:
            cur_table = '表%s.%s.%s' % (mt.group(1), mt.group(2), mt.group(3))
            cur_prefix = mt.group(4)
            continue
        if ln.startswith('续表'):
            # 续表沿用上一个表号
            mt2 = TABLE_RE.search(ln)
            if mt2:
                cur_table = '表%s.%s.%s' % (mt2.group(1), mt2.group(2), mt2.group(3))
                cur_prefix = mt2.group(4)
            continue
        mc = CODE_RE.match(ln)
        if mc:
            flush()
            buf = dict(code=mc.group(1), page=page, table=cur_table, appendix=cur_app,
                       prefix=cur_prefix, lines=[], name='', unit='', rule_lines=[],
                       feat_lines=[], work_lines=[], numbered=[])
            continue
        if buf is None:
            continue
        # 表头行不入正文
        if ln in ('项目编码', '项目名称', '项目特征', '计量单位', '工程量计算规则', '工作内容'):
            continue
        buf['lines'].append(ln)
        mu = UNIT_RE.match(ln)
        if mu:
            if not buf['unit']:
                buf['unit'] = mu.group(1)
            continue
        mn = NUMBERED_RE.match(ln)
        if mn:
            buf['numbered'].append((int(mn.group(1)), mn.group(2)))
            continue
        if any(k in ln for k in RULE_KW) and cjk(ln) >= 2:
            buf['rule_lines'].append(ln)
flush()

# 名称与特征/工作内容归属
for r in records:
    # 名称：编码后第一条「无编号、短、以汉字为主」的行
    for ln in r['lines']:
        if NUMBERED_RE.match(ln) or UNIT_RE.match(ln):
            continue
        if 2 <= len(ln) <= 30 and cjk(ln) >= 2 and not re.match(r'^\d', ln):
            r['name'] = ln
            break
    # 编号项按词性分：名词性→特征，动词性→工作内容
    for n, s in r['numbered']:
        if any(k in s for k in FEAT_NOUN):
            r['feat_lines'].append('%d.%s' % (n, s))
        elif any(k in s for k in WORK_VERB):
            r['work_lines'].append('%d.%s' % (n, s))
        else:
            # 无法判定 → 归入未定位，标疑似错位
            r['feat_lines'].append('?%d.%s' % (n, s))
    r['rule_text'] = '\n'.join(r['rule_lines'])
    r['feat_text'] = '\n'.join(r['feat_lines'])
    r['work_text'] = '\n'.join(r['work_lines'])
    r['suspect'] = 'Y' if any(x.startswith('?') for x in r['feat_lines']) else 'N'

print('抽到记录:', len(records), '其中带名称:', sum(1 for r in records if r['name']),
      '带单位:', sum(1 for r in records if r['unit']), '带规则:', sum(1 for r in records if r['rule_text']))
dup = [c for c, n in Counter(r['code'] for r in records).items() if n > 1]
print('重复编码:', len(dup), dup[:5])

with open(os.path.join(OUT, 'GBT50854_清单项目.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['项目编码9位', '项目名称', '计量单位_OCR', '工程量计算规则_原文', '项目特征_原文',
                '工作内容_原文', '附录', '表号', '出处页', '疑似错位', 'standard_version', 'source', 'ocr_confidence'])
    for r in sorted(records, key=lambda x: (x['code'])):
        w.writerow([r['code'], r['name'], r['unit'], r['rule_text'], r['feat_text'], r['work_text'],
                    r['appendix'], r['table'], r['page'], r['suspect'], '2024', SRC_TAG, CONF])

# ---------- 对账：广联达 2024 索引 + 2013 明文库（单位/规则基线） ----------
con = sqlite3.connect(BQDB)
con.row_factory = sqlite3.Row
g2024 = {r['code']: dict(r) for r in con.execute("SELECT code,name FROM bq_index WHERE lib='2024'")}
g2013 = {r['code']: dict(r) for r in con.execute("SELECT code,name,unit,rule FROM bq_item WHERE lib='2013'")}
g2013_idx = {r['code']: dict(r) for r in con.execute("SELECT code,name FROM bq_index WHERE lib='2013'")}
n_index_2024 = len(g2024)

o = {}
for r in records:
    o.setdefault(r['code'], r)
only_std = sorted(set(o) - set(g2024))
only_gld = sorted(set(g2024) - set(o))
both = sorted(set(o) & set(g2024))

name_diff = []
for c in both:
    a = re.sub(r'\s+', '', o[c]['name'])
    b = re.sub(r'\s+', '', g2024[c]['name'])
    if a and b and a != b:
        ratio = difflib.SequenceMatcher(None, a, b).ratio()
        name_diff.append((c, o[c]['name'], g2024[c]['name'], round(ratio, 3), o[c]['page']))

unit_diff = []
rule_diff = []
for c in both:
    base = g2013.get(c)
    if not base:
        continue
    ou, bu = o[c]['unit'], (base['unit'] or '').strip()
    if ou and bu and ou != bu:
        unit_diff.append((c, o[c]['name'], bu, ou, o[c]['page']))
    ru, br = o[c]['rule_text'] or '', base['rule'] or ''
    if ru and br:
        a = re.sub(r'\s+', '', ru)
        b = re.sub(r'\s+', '', br)
        ratio = difflib.SequenceMatcher(None, a, b).ratio()
        if ratio < 0.85:
            rule_diff.append((c, o[c]['name'], round(ratio, 3), o[c]['page'], br[:70], ru[:70]))

# ---------- 入库 ----------
con.execute('''DROP TABLE IF EXISTS std2024_item''')
con.execute('''CREATE TABLE std2024_item(code TEXT PRIMARY KEY, name TEXT, unit_ocr TEXT,
  unit_verified TEXT, rule_text TEXT, feat_text TEXT, work_text TEXT, appendix TEXT, table_no TEXT,
  page INTEGER, suspect_misalign TEXT, standard_version TEXT, source TEXT, ocr_confidence REAL,
  gld2024_name TEXT, name_match TEXT, unit_2013 TEXT, unit_conflict TEXT, rule_similarity REAL)''')
rows = []
for c in sorted(o):
    r = o[c]
    g = g2024.get(c)
    b = g2013.get(c) or {}
    nm_a = re.sub(r'\s+', '', r['name'])
    nm_b = re.sub(r'\s+', '', (g['name'] if g else '') or '')
    if not g:
        nm_match = '广联达无此编码'
    elif nm_a == nm_b:
        nm_match = '完全一致'
    else:
        ratio = difflib.SequenceMatcher(None, nm_a, nm_b).ratio()
        nm_match = '近似%.2f' % ratio
    u13 = (b.get('unit') or '').strip()
    uconf = 'Y' if (r['unit'] and u13 and r['unit'] != u13) else ('N' if r['unit'] and u13 else '未比对')
    ru = re.sub(r'\s+', '', r['rule_text'] or '')
    br = re.sub(r'\s+', '', (b.get('rule') or ''))
    sim = round(difflib.SequenceMatcher(None, ru, br).ratio(), 3) if (ru and br) else None
    # 编码/单位可信度：有广联达同编码 + 名称一致 → 编码可信；单位与 2013 一致 → 单位可信
    unit_verified = '与2013一致' if uconf == 'N' else ('与2013冲突' if uconf == 'Y' else '待核实')
    rows.append((c, r['name'], r['unit'], unit_verified, r['rule_text'], r['feat_text'], r['work_text'],
                 r['appendix'], r['table'], r['page'], r['suspect'], '2024', SRC_TAG, CONF,
                 (g['name'] if g else None), nm_match, u13 or None, uconf, sim))
con.executemany('INSERT INTO std2024_item VALUES(%s)' % ','.join('?'*19), rows)
con.commit()

# ---------- 报告 ----------
rep = io.StringIO()
rep.write('# GB/T 50854-2024 房建装饰 清单项目表 × 广联达 2024 索引 对账\n\n')
rep.write('- OCR 源：`%s`（108 页，77,120 字，平均置信 **0.9855**）\n' % os.path.basename(OCR))
rep.write('- 抽取：`附录 A–R` 表 **%d 张**，清单项目 **%d 条**（带名称 %d、带单位 %d、带计算规则 %d）\n'
          % (len(set(r['table'] for r in records if r['table'])), len(o),
             sum(1 for r in o.values() if r['name']), sum(1 for r in o.values() if r['unit']),
             sum(1 for r in o.values() if r['rule_text'])))
rep.write('- 广联达 2024 索引：**%d 条**（`jiangxi_bq.db` `bq_index` lib=2024）；匹配上 **%d** 条\n\n'
          % (n_index_2024, len(both)))
rep.write('## 1. 条数与匹配\n\n| 项 | 数 |\n|---|---|\n')
rep.write('| 国标抽取 | %d |\n| 广联达索引 | %d |\n| 双方都有 | %d |\n| 仅国标（新增/改名/OCR 错） | %d |\n| 仅广联达（删除/编码变化/OCR 漏） | %d |\n'
          % (len(o), n_index_2024, len(both), len(only_std), len(only_gld)))
rep.write('\n## 2. 名称不一致（%d）\n\n| 编码 | 国标名称 | 广联达名称 | 相似度 | 页 |\n|---|---|---|---|---|\n' % len(name_diff))
for c, a, b, r, p in name_diff[:80]:
    rep.write('| %s | %s | %s | %.2f | %d |\n' % (c, a, b, r, p))
rep.write('\n## 3. 计量单位修订候选（国标 2024 vs 广联达 **2013 明文库**，同 9 位编码，%d 条）\n\n'
          '> 2024 索引不含单位字段（`清单数据.dat` 加密），故单位基线用 2013 明文库；差异即「计量单位修订」候选，须回 PDF 页裁图复核。\n\n' % len(unit_diff))
rep.write('| 编码 | 项目名称 | 2013 单位 | 2024(OCR) 单位 | 页 |\n|---|---|---|---|---|\n')
for c, n, bu, ou, p in unit_diff:
    rep.write('| %s | %s | %s | **%s** | %d |\n' % (c, n, bu, ou, p))
rep.write('\n## 4. 计算规则修订候选（相似度 <0.85，%d 条）\n\n' % len(rule_diff))
rep.write('| 编码 | 项目名称 | 相似度 | 页 | 2013 规则(截断) | 2024 OCR(截断) |\n|---|---|---|---|---|---|\n')
for c, n, r, p, b, a in rule_diff[:120]:
    rep.write('| %s | %s | %.2f | %d | %s | %s |\n' % (c, n, r, p, b.replace('|', '/'), a.replace('|', '/')))
rep.write('\n## 5. 仅国标有（%d 条，前 60）\n\n' % len(only_std))
for c in only_std[:60]:
    r = o[c]
    rep.write('- `%s` %s（%s，第 %d 页）\n' % (c, r['name'], r['unit'] or '单位待核实', r['page']))
rep.write('\n## 6. 仅广联达有（%d 条，前 60）\n\n' % len(only_gld))
for c in only_gld[:60]:
    rep.write('- `%s` %s\n' % (c, g2024[c]['name']))
rep.write('\n## 7. 质量边界与待核实\n\n')
rep.write('- OCR 按行重建，`项目特征/计算规则/工作内容` 三列常跨行合并、列序错位：本抽取把「名词性编号项」归项目特征、「动词性编号项」归工作内容，无法判定的加 `?` 前缀并在 `疑似错位=Y`，共 **%d 条**。\n'
          % sum(1 for r in records if r['suspect'] == 'Y'))
rep.write('- **编码**：与广联达 2024 索引同编码 %d 条 → 可信；仅国标有 %d 条须回 PDF 复核（可能是 OCR 断字或 2024 新增项目）。\n'
          % (len(both), len(only_std)))
rep.write('- **单位**：与 2013 明文库同编码可比 %d 条，一致 %d、冲突 %d（=修订候选）；其余标「待核实」。\n'
          % (sum(1 for x in rows if x[17] != '未比对'), sum(1 for x in rows if x[17] == 'N'),
             sum(1 for x in rows if x[17] == 'Y')))
rep.write('- **数值**：本表不含数值字段（标准是规则文本），不存在数值 OCR 风险。\n')
open(os.path.join(OUT, '对账_广联达索引4207.md'), 'w', encoding='utf-8').write(rep.getvalue())

with open(os.path.join(OUT, '差异_计量单位修订.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '项目名称', '2013单位', '2024_OCR单位', '出处页'])
    w.writerows(unit_diff)
with open(os.path.join(OUT, '差异_计算规则修订.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '项目名称', '相似度', '出处页', '2013规则', '2024_OCR规则'])
    w.writerows(rule_diff)

print('\n=== 对账结果 ===')
print('国标 %d / 广联达2024 %d / 都有 %d / 仅国标 %d / 仅广联达 %d'
      % (len(o), n_index_2024, len(both), len(only_std), len(only_gld)))
print('名称不一致 %d；单位修订候选 %d；规则修订候选 %d；疑似列错位 %d'
      % (len(name_diff), len(unit_diff), len(rule_diff), sum(1 for r in records if r['suspect'] == 'Y')))
print('表数 %d；附录 %s' % (len(set(r['table'] for r in records if r['table'])),
                          sorted(set(r['appendix'] for r in records if r['appendix']))))
con.close()
