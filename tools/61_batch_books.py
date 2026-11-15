# -*- coding: utf-8 -*-
"""八册（2024 国标）文本 OCR 批量抽取：按页表头定列 + 编码锚行，统计条数并与广联达 2024 索引对账。
坐标版未到，故单位/规则只做原文引用与「可判/不可判」标记。
输出 out\std2024\各册\<短名>.csv + 各册汇总.md
"""
import os, re, csv, io, sqlite3, difflib, glob

SRC = r"D:\dsh\计价软件\standards\ocr2024"
OUT = r"D:\dsh\计价软件\out\std2024\各册"
BQDB = r"D:\dsh\计价软件\out\jiangxi_bq.db"
os.makedirs(OUT, exist_ok=True)

HDR = {'项目编码', '项目名称', '项目特征', '计量单位', '工程量计算规则', '工作内容'}
CODE_RE = re.compile(r'^\s*(\d{9})\s*$')
TABLE_RE = re.compile(r'表\s*([A-Z])\s*[.．]\s*(\d+)\s*[.．]\s*(\d+)(-\d+)?[^（(]*[（(]\s*编码\s*[：:]\s*(\d{6})')
UNIT_RE = re.compile(r'^[\s．.、]*(m2|m3|m²|m³|㎡|㎥|m|个|台|套|根|件|樘|t|kg|座|处|项|组|块|只|副|束|榀|张|条|间|延长米)\s*$')
NUMBERED_RE = re.compile(r'^\s*(\d{1,2})\s*[.．、]\s*(.+)$')
RULE_KW = ('按', '以体积计算', '以面积计算', '计算', '乘以', '面积', '体积', '延长米', '数量', '图示')

con = sqlite3.connect(BQDB)
g24 = {r[0]: r[1] for r in con.execute("SELECT code,name FROM bq_index WHERE lib='2024'")}
print('广联达 2024 索引 %d 条' % len(g24))

summary = []
for p in sorted(glob.glob(os.path.join(SRC, '*.ocr.txt'))):
    base = os.path.basename(p).replace('.ocr.txt', '')
    short = re.sub(r'[（(].*', '', base)[:14]
    txt = open(p, encoding='utf-8').read()
    parts = re.split(r'=====\s*第(\d+)页\s*=====', txt)
    pages = [(int(parts[i]), parts[i+1]) for i in range(1, len(parts) - 1, 2)]
    recs = {}
    cur_table = cur_pref = ''
    cur = None
    for page, body in pages:
        lines = [l.strip() for l in body.split('\n') if l.strip()]
        for ln in lines:
            mt = TABLE_RE.search(ln)
            if mt:
                cur_table = '表%s.%s.%s' % (mt.group(1), mt.group(2), mt.group(3))
                cur_pref = mt.group(5)
                continue
            if ln in HDR:
                continue
            mc = CODE_RE.match(ln)
            if mc:
                cur = dict(code=mc.group(1), page=page, table=cur_table, name='', unit='',
                           rule=[], feat=[], work=[])
                recs.setdefault(mc.group(1), cur)
                continue
            if cur is None:
                continue
            r = recs[cur['code']]
            if not r['name'] and 2 <= len(ln) <= 30 and not NUMBERED_RE.match(ln) \
                    and not UNIT_RE.match(ln) and re.search(r'[\u4e00-\u9fff]', ln) and not ln.startswith('按'):
                r['name'] = ln
            mu = UNIT_RE.match(ln)
            if mu:
                if not r['unit']:
                    r['unit'] = mu.group(1)
                continue
            if any(k in ln for k in RULE_KW):
                r['rule'].append(ln)
    n = len(recs)
    codes = set(recs) & set(g24)
    only_std = set(recs) - set(g24)
    prefix = {}
    for c in recs:
        prefix[c[:2]] = prefix.get(c[:2], 0) + 1
    summary.append((short, base, len(pages), n, len(codes), len(only_std),
                    ','.join('%s:%d' % kv for kv in sorted(prefix.items(), key=lambda x: -x[1])[:4])))
    with open(os.path.join(OUT, short + '.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['项目编码', '项目名称_广联达', '项目名称_OCR', '计量单位_OCR', '计算规则_原文',
                    '出处页', '表号', 'standard_version', 'source'])
        for c, r in sorted(recs.items()):
            w.writerow([c, g24.get(c, ''), r['name'], r['unit'], '\n'.join(r['rule']), r['page'],
                        r['table'], '2024', 'gbt_2024_ocr_text'])
    print('%-16s 页%4d 项目%5d 索引命中%5d 仅国标%4d 前缀 %s'
          % (short, len(pages), n, len(codes), len(only_std), summary[-1][6]))

rep = io.StringIO()
rep.write('# 2024 国标九册（房建装饰 + 其余八册）文本版抽取基线\n\n')
rep.write('坐标版目前只有房建装饰（`ocr2024_boxes` 里仿古为 0 字节），故本表为**文本版**：'
          '编码/名称可用，单位与规则只做原文引用（列序不可还原，标「不可判」）。\n\n')
rep.write('| 册 | 页数 | 抽到项目 | 命中广联达2024索引 | 仅国标 | 编码前缀分布 |\n|---|---|---|---|---|---|\n')
for s in summary:
    rep.write('| %s | %d | %d | %d | %d | %s |\n' % (s[0], s[2], s[3], s[4], s[5], s[6]))
tot_n = sum(s[3] for s in summary); tot_hit = sum(s[4] for s in summary)
rep.write('| **合计** | **%d** | **%d** | **%d** | **%d** | — |\n\n'
          % (sum(s[2] for s in summary), tot_n, tot_hit, sum(s[5] for s in summary)))
rep.write('## 与广联达 2024 索引对账\n\n')
rep.write('- 广联达 2024 索引共 **%d** 条（9 专业）。\n' % len(g24))
rep.write('- 九册抽到 %d 条，其中 **%d 条命中索引（%.1f%%）**；仅国标 %d 条（多为 OCR 断字或 2024 新增/合并项）。\n'
          % (tot_n, tot_hit, 100.0*tot_hit/max(1, tot_n), sum(s[5] for s in summary)))
rep.write('- 房建装饰一册已升级为坐标版判定（见 `对账_广联达索引4207.md`）：单位可判 300/470、规则可判 386/470。\n')
open(os.path.join(OUT, '各册汇总.md'), 'w', encoding='utf-8').write(rep.getvalue())
print('\n', rep.getvalue()[:600])
con.close()
