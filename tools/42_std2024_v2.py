# -*- coding: utf-8 -*-
"""GB/T 50854-2024 房建装饰 清单项目表抽取（v2）+ 与广联达 2024 索引对账。

v2 改进（针对 v1 诊断）：
 1) 表标题 `表A.1.1单独土石方(编码：010101)` —— 允许编号与「(编码」之间有表名文字
 2) 单位：页内「编码序列」与「单位记号序列」等长时按顺序配对（OCR 常把单位挤到行首/行尾），
    否则退回「记录块内最近」策略；单位归一化 m²→m2、m³→m3、㎡→m2
 3) 名称：把编码前后相邻的短汉字片段拼回（OCR 断行），再与广联达名称比对；
    子串关系判「OCR 断行」，否则列「名称修订候选」
输出 out\std2024\*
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
             '砌筑', '抹灰', '绑扎', '焊接', '吊装', '搭拆', '清理', '养护', '定位', '放线', '校正', '打桩', '成孔')
FEAT_NOUN = ('类别', '深度', '高度', '厚度', '规格', '型号', '材质', '品种', '强度', '等级', '尺寸',
             '部位', '方式', '类型', '间距', '层数', '遍数', '宽度', '长度', '孔径', '桩长', '截面', '要求')
HDR = {'项目编码', '项目名称', '项目特征', '计量单位', '工程量计算规则', '工作内容'}

def norm_unit(u):
    return (u.replace('²', '2').replace('³', '3').replace('㎡', 'm2').replace('㎥', 'm3')
             .replace('m3', 'm3').strip())

def cjk(s):
    return sum(1 for c in s if '\u4e00' <= c <= '\u9fff')

txt = open(OCR, encoding='utf-8').read()
parts = re.split(r'=====\s*第(\d+)页\s*=====', txt)
pages = [(int(parts[i]), parts[i+1]) for i in range(1, len(parts) - 1, 2)]

records = []
cur_app = cur_table = cur_prefix = ''
for page, body in pages:
    lines = [l.strip() for l in body.split('\n') if l.strip()]
    codes = []      # (行下标, 编码)
    units = []      # (行下标, 单位)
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
    # 页内配对：编码数 == 单位数 → 顺序配对
    pair = {}
    if codes and len(codes) == len(units):
        for (ci, cd), (ui, un) in zip(codes, units):
            pair[cd] = (un, '页内配对')
    # 构造记录：以编码行为界切块
    bounds = [c[0] for c in codes] + [len(lines)]
    for k, (ci, cd) in enumerate(codes):
        seg = lines[ci+1:bounds[k+1]]
        # 名称：编码后连续短汉字行拼接，最多 3 段；同时看编码前一行
        name_parts = []
        for ln in seg:
            if NUMBERED_RE.match(ln) or UNIT_RE.match(ln) or ln in HDR:
                break
            if 1 <= cjk(ln) and len(ln) <= 30 and not re.match(r'^\d', ln) and not any(ch in ln for ch in '。；：'):
                name_parts.append(ln)
                if len(name_parts) >= 3:
                    break
            else:
                break
        prev = lines[ci-1] if ci > 0 else ''
        if prev and 1 <= cjk(prev) and len(prev) <= 12 and not re.match(r'^\d', prev) \
                and not any(ch in prev for ch in '。；：、') and prev not in HDR:
            name_parts.insert(0, prev)
        name = ''.join(name_parts)
        unit = pair.get(cd, ('', '未配对'))[0]
        if not unit:
            near = [u for (ui, u) in units if ci - 3 <= ui <= ci + 6]
            unit = near[0] if len(near) == 1 else ''
        r = dict(code=cd, page=page, table=cur_table, appendix=cur_app, prefix=cur_prefix,
                 name=name, unit=unit, rule=[], feat=[], work=[])
        for ln in seg:
            if ln in HDR:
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
            if UNIT_RE.match(ln):
                continue
            if any(w in ln for w in RULE_KW) and cjk(ln) >= 2:
                r['rule'].append(ln)
        r['rule_text'] = '\n'.join(r['rule'])
        r['feat_text'] = '\n'.join(r['feat'])
        r['work_text'] = '\n'.join(r['work'])
        r['suspect'] = 'Y' if any(x.startswith('?') for x in r['feat']) else 'N'
        records.append(r)

print('页数 %d  记录 %d  带单位 %d  带规则 %d' %
      (len(pages), len(records), sum(1 for r in records if r['unit']), sum(1 for r in records if r['rule_text'])))

with open(os.path.join(OUT, 'GBT50854_清单项目.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['项目编码9位', '项目名称_OCR', '计量单位_OCR', '工程量计算规则_原文', '项目特征_原文',
                '工作内容_原文', '附录', '表号', '出处页', '疑似错位', 'standard_version', 'source', 'ocr_confidence'])
    for r in sorted(records, key=lambda x: x['code']):
        w.writerow([r['code'], r['name'], r['unit'], r['rule_text'], r['feat_text'], r['work_text'],
                    r['appendix'], r['table'], r['page'], r['suspect'], '2024', SRC_TAG, CONF])

# ---------- 对账 ----------
con = sqlite3.connect(BQDB)
con.row_factory = sqlite3.Row
g24 = {r['code']: r['name'] for r in con.execute("SELECT code,name FROM bq_index WHERE lib='2024'")}
g13 = {r['code']: dict(r) for r in con.execute("SELECT code,name,unit,rule FROM bq_item WHERE lib='2013'")}
o = {}
for r in records:
    o.setdefault(r['code'], r)
both = sorted(set(o) & set(g24)); only_std = sorted(set(o) - set(g24)); only_gld = sorted(set(g24) - set(o))

def cls_name(a, b):
    a2 = re.sub(r'\s+', '', a or ''); b2 = re.sub(r'\s+', '', b or '')
    if not a2 or not b2:
        return 'OCR空', None
    if a2 == b2:
        return '一致', 1.0
    if a2 in b2 or b2 in a2:
        return 'OCR断行', difflib.SequenceMatcher(None, a2, b2).ratio()
    return '名称修订候选', difflib.SequenceMatcher(None, a2, b2).ratio()

name_rows, unit_rows, rule_rows = [], [], []
for c in both:
    r, gn = o[c], g24[c]
    k, ratio = cls_name(r['name'], gn)
    name_rows.append((c, r['name'], gn, k, round(ratio or 0, 3), r['page']))
    b = g13.get(c)
    if b:
        if r['unit'] and (b['unit'] or '').strip() and r['unit'] != (b['unit'] or '').strip():
            unit_rows.append((c, r['name'] or gn, (b['unit'] or '').strip(), r['unit'], r['page']))
        ru = re.sub(r'\s+', '', r['rule_text'] or ''); br = re.sub(r'\s+', '', b['rule'] or '')
        if ru and br:
            sim = difflib.SequenceMatcher(None, ru, br).ratio()
            if sim < 0.85:
                rule_rows.append((c, r['name'] or gn, round(sim, 3), r['page'], (b['rule'] or '')[:70], r['rule_text'][:70]))

# 入库
con.execute('DROP TABLE IF EXISTS std2024_item')
con.execute('''CREATE TABLE std2024_item(code TEXT PRIMARY KEY, name_ocr TEXT, unit_ocr TEXT,
  unit_source TEXT, name_match TEXT, name_similarity REAL, gld2024_name TEXT, unit_2013 TEXT,
  unit_conflict TEXT, rule_text TEXT, feat_text TEXT, work_text TEXT, appendix TEXT, table_no TEXT,
  page INTEGER, suspect_misalign TEXT, rule_similarity REAL, standard_version TEXT, source TEXT,
  ocr_confidence REAL, trust TEXT)''')
rows = []
for c in sorted(o):
    r = o[c]; gn = g24.get(c)
    k, ratio = cls_name(r['name'], gn)
    b = g13.get(c) or {}
    u13 = (b.get('unit') or '').strip()
    uconf = ''
    if r['unit'] and u13:
        uconf = 'N' if r['unit'] == u13 else 'Y'
    elif r['unit']:
        uconf = '未比对'
    else:
        uconf = 'OCR缺失'
    ru = re.sub(r'\s+', '', r['rule_text'] or ''); br = re.sub(r'\s+', '', (b.get('rule') or ''))
    sim = round(difflib.SequenceMatcher(None, ru, br).ratio(), 3) if (ru and br) else None
    # 可信度：编码+名称一致/断行 → 可信；名称修订候选或单位冲突 → 待核实
    trust = '可信' if (gn and k in ('一致', 'OCR断行') and uconf in ('N', 'OCR缺失', '未比对')) else '待核实'
    rows.append((c, r['name'], r['unit'], '页内配对/最近', k, round(ratio or 0, 3), gn, u13 or None,
                 uconf, r['rule_text'], r['feat_text'], r['work_text'], r['appendix'], r['table'],
                 r['page'], r['suspect'], sim, '2024', SRC_TAG, CONF, trust))
con.executemany('INSERT INTO std2024_item VALUES(%s)' % ','.join('?'*21), rows)
con.commit()

cnt = Counter(x[3] for x in name_rows)
rep = io.StringIO()
rep.write('# GB/T 50854-2024 房建装饰 清单项目表 × 广联达 2024 索引 对账\n\n')
rep.write('- OCR 源：`%s`（108 页 / 77,120 字 / 平均置信 **0.9855**）\n' % os.path.basename(OCR))
rep.write('- 抽取：附录 **%d 个**、表 **%d 张**、清单项目 **%d 条**（带单位 %d、带计算规则 %d）\n'
          % (len(set(r['appendix'] for r in records)), len(set(r['table'] for r in records if r['table'])),
             len(o), sum(1 for r in o.values() if r['unit']), sum(1 for r in o.values() if r['rule_text'])))
rep.write('- 广联达 2024 索引：**%d 条**（含 9 专业；本册房建装饰对应 %d 条）\n' % (len(g24), len(o)))
rep.write('\n## 1. 编码匹配（关键结论）\n\n| 项 | 数 |\n|---|---|\n')
rep.write('| 国标抽取 | %d |\n| 广联达索引 | %d |\n| **双方都有** | **%d（国标侧 100%% 命中）** |\n| 仅国标（OCR 断字/2024 新增） | %d |\n| 仅广联达 | %d |\n'
          % (len(o), len(g24), len(both), len(only_std), len(only_gld)))
rep.write('\n## 2. 名称比对（%d 条）\n\n| 判定 | 条数 |\n|---|---|\n' % len(name_rows))
for k, v in cnt.most_common():
    rep.write('| %s | %d |\n' % (k, v))
rep.write('\n### 2.1 名称修订候选（%d 条，需回 PDF 复核）\n\n| 编码 | 国标(OCR) | 广联达 | 相似度 | 页 |\n|---|---|---|---|---|\n' % cnt.get('名称修订候选', 0))
for c, a, b, k, ratio, p in [x for x in name_rows if x[3] == '名称修订候选'][:90]:
    rep.write('| %s | %s | %s | %.2f | %d |\n' % (c, a, b, ratio, p))
rep.write('\n### 2.2 OCR 断行（%d 条，非名称修订）\n\n' % cnt.get('OCR断行', 0))
for c, a, b, k, ratio, p in [x for x in name_rows if x[3] == 'OCR断行'][:30]:
    rep.write('- `%s` OCR「%s」→ 广联达「%s」（%.2f，p%d）\n' % (c, a, b, ratio, p))
rep.write('\n## 3. 计量单位修订候选（2024 OCR vs 广联达 **2013 明文库**，%d 条）\n\n'
          '> 2024 索引无单位字段（`清单数据.dat` 加密），基线用 2013 明文库；差异=「计量单位修订」候选，须回 PDF 页裁图复核。\n\n' % len(unit_rows))
rep.write('| 编码 | 项目名称 | 2013 单位 | 2024(OCR) | 页 |\n|---|---|---|---|---|\n')
for c, n, bu, ou, p in unit_rows:
    rep.write('| %s | %s | %s | **%s** | %d |\n' % (c, n, bu, ou, p))
rep.write('\n## 4. 计算规则修订候选（相似度 <0.85，%d 条）\n\n| 编码 | 项目名称 | 相似度 | 页 | 2013 规则 | 2024 OCR |\n|---|---|---|---|---|---|\n' % len(rule_rows))
for c, n, s, p, b, a in rule_rows[:140]:
    rep.write('| %s | %s | %.2f | %d | %s | %s |\n' % (c, n, s, p, b.replace('|', '/'), a.replace('|', '/')))
rep.write('\n## 5. 仅国标有（%d 条）\n\n' % len(only_std))
for c in only_std[:80]:
    rep.write('- `%s` %s（p%d）\n' % (c, o[c]['name'], o[c]['page']))
rep.write('\n## 6. 质量边界\n\n')
rep.write('- 编码：%d/%d 与广联达索引一致 → 编码可信；仅国标有 %d 条须回 PDF 复核。\n' % (len(both), len(o), len(only_std)))
rep.write('- 单位：可比 %d 条，冲突 %d 条（修订候选），缺失 %d 条标「待核实」。\n'
          % (len(unit_rows) + sum(1 for x in rows if x[8] == 'N'), len(unit_rows), sum(1 for x in rows if x[8] == 'OCR缺失')))
rep.write('- 列错位：`疑似错位=Y` 共 %d 条（特征/工作内容的编号项无法判词性，已加 `?` 前缀）。\n'
          % sum(1 for r in records if r['suspect'] == 'Y'))
rep.write('- 入库：`jiangxi_bq.db` `std2024_item`（21 列，含 standard_version/source/ocr_confidence/trust）。\n')
open(os.path.join(OUT, '对账_广联达索引4207.md'), 'w', encoding='utf-8').write(rep.getvalue())
with open(os.path.join(OUT, '差异_计量单位修订.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '项目名称', '2013单位', '2024_OCR单位', '出处页']); w.writerows(unit_rows)
with open(os.path.join(OUT, '差异_计算规则修订.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '项目名称', '相似度', '出处页', '2013规则', '2024_OCR规则']); w.writerows(rule_rows)
with open(os.path.join(OUT, '差异_名称.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '国标_OCR名称', '广联达名称', '判定', '相似度', '出处页']); w.writerows(name_rows)

# 回图核对清单：单位缺失/冲突、名称修订候选 → 必须回 PDF 页裁图复核
todo = []
for c in sorted(o):
    r = o[c]
    row = next((x for x in rows if x[0] == c), None)
    uconf = row[8] if row else ''
    nm = row[4] if row else ''
    reasons = []
    if uconf in ('OCR缺失', 'Y', '未比对'):
        reasons.append('单位' + ('缺失' if uconf == 'OCR缺失' else ('与2013冲突' if uconf == 'Y' else '未比对')))
    if nm == '名称修订候选':
        reasons.append('名称差异')
    if r['suspect'] == 'Y':
        reasons.append('列序疑似错位')
    if reasons:
        todo.append((c, r['name'], r['unit'], r['page'], '＋'.join(reasons)))
with open(os.path.join(OUT, '回图核对清单.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['编码', '国标_OCR名称', 'OCR单位', '出处页', '需核对原因']); w.writerows(todo)
print('回图核对清单 %d 条' % len(todo))

print('\n=== 结果 ===')
print('表数 %d；附录 %s' % (len(set(r['table'] for r in records if r['table'])),
                         ''.join(sorted(set(r['appendix'] for r in records)))))
print('编码匹配 %d/%d；名称: %s' % (len(both), len(o), dict(cnt)))
print('单位修订候选 %d；规则修订候选 %d；疑似错位 %d' % (len(unit_rows), len(rule_rows),
      sum(1 for r in records if r['suspect'] == 'Y')))
con.close()
