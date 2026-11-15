# -*- coding: utf-8 -*-
"""2024 单位务实方案：2013 同码继承 + OCR strict 交叉 + 其余待核实。

口径（Chief 2026-11-09）：
  - 2024 编码若在 2013 库有同码 → 继承 2013 单位，标「待核实（继承自 2013）」，**不得当已核值用于计算**；
  - OCR strict（unit_src in strict/multi）与继承值一致的，记「一致」；不一致的记「冲突」（不采用）；
  - 2013 无同码但 OCR strict 有值的，记「仅 OCR 候选」；都没有的 → 「待核实」。
规则不继承（变化太大）。

输出 out\\std2024\\单位继承_2013.md + 单位继承_2013.csv
"""
import sqlite3, csv, os, collections, io, glob

BQ = r'D:\dsh\计价软件\out\jiangxi_bq.db'
V8 = r'D:\dsh\计价软件\out\std2024\各册_v8'
OUT = r'D:\dsh\计价软件\out\std2024'

con = sqlite3.connect(BQ)
con.row_factory = sqlite3.Row
_seen = set()
g24 = []
for r in con.execute("SELECT code,name FROM bq_index WHERE lib='2024'"):
    if r['code'] and r['code'] not in _seen:
        _seen.add(r['code'])
        g24.append(dict(r))
# 2013 库单位（bq_item）
g13 = {}
for r in con.execute("SELECT code,name,unit FROM bq_item WHERE lib='2013'"):
    if r['code'] and r['unit']:
        g13.setdefault(r['code'], []).append((r['name'], r['unit'].strip()))
con.close()
# 交叉：bq_rule 里 2013 单位（在 gld.sqlite）
rule13 = collections.defaultdict(set)
try:
    con2 = sqlite3.connect(r'D:\dsh\计价软件\out\gld.sqlite')
    for r in con2.execute("SELECT code, unit FROM bq_rule WHERE unit IS NOT NULL AND unit<>''"):
        if r[0]:
            rule13[r[0]].add((r[1] or '').strip())
    con2.close()
except Exception as e:
    print('bq_rule 交叉跳过:', e)

# OCR strict 单位（各册 v8）
ocr = {}
for p in glob.glob(os.path.join(V8, '*_项目.csv')):
    for r in csv.DictReader(open(p, encoding='utf-8-sig')):
        src = r['unit_src'] or ''
        if r['计量单位_OCR'] and src in ('strict', 'multi'):
            ocr[r['项目编码']] = (r['计量单位_OCR'].strip(), src)

def norm(u):
    return (u or '').replace('m2', 'm²').replace('m3', 'm³').strip()

rows = []
for r in g24:
    code, name = r['code'], r['name']
    cands = g13.get(code) or []
    inherit = ''
    if cands:
        units = sorted(set(norm(u) for _, u in cands))
        inherit = '/'.join(units)
    elif rule13.get(code):
        inherit = '/'.join(sorted(set(norm(u) for u in rule13[code])))
    if cands and rule13.get(code):
        u1 = set(norm(u) for _, u in cands)
        u2 = set(norm(u) for u in rule13[code])
        if u1 and u2 and not (u1 & u2):
            inherit = '/'.join(sorted(u1 | u2)) + '（两源不一致）'
    oc, osrc = ocr.get(code, ('', ''))
    if inherit and oc:
        status = '一致(继承值=OCR strict)' if norm(oc) in inherit.split('/') else '冲突(不采用OCR)'
    elif inherit:
        status = '继承待核实'
    elif oc:
        status = '仅OCR候选(无2013同码)'
    else:
        status = '待核实(无值)'
    rows.append([code, name, inherit, oc, osrc, status])

cnt = collections.Counter(r[5] for r in rows)
n = len(rows)
n_inh = sum(1 for r in rows if r[2])
n_ocr = sum(1 for r in rows if r[3])
n_agree = cnt.get('一致(继承值=OCR strict)', 0)
n_conflict = cnt.get('冲突(不采用OCR)', 0)
n_only_ocr = cnt.get('仅OCR候选(无2013同码)', 0)
n_pending = n - n_inh - n_only_ocr

with open(os.path.join(OUT, '单位继承_2013.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['2024编码', '2024名称', '继承2013单位(待核实)', 'OCR strict单位', 'unit_src', '状态'])
    w.writerows(rows)

rep = io.StringIO()
rep.write('# 2024 计量单位务实方案：2013 同码继承（2026-11-09）\n\n')
rep.write('**口径**：2024 编码在 2013 库有同码 → 继承 2013 单位，标「待核实（继承自 2013）」，**不得当已核值用于计算**；\n')
rep.write('OCR strict 只用来交叉，不作为独立来源；规则**不继承**（变化太大）。\n\n')
rep.write('## 1. 覆盖\n\n')
rep.write('| 项 | 条数 | 占 2024 唯一编码 %d |\n|---|---|---|\n' % n)
rep.write('| 有 2013 同码、可继承 | **%d** | %.1f%% |\n' % (n_inh, 100.0 * n_inh / n))
rep.write('| 其中 OCR strict 与继承值一致 | %d | %.1f%% |\n' % (n_agree, 100.0 * n_agree / n))
rep.write('| 其中 OCR strict 与继承值冲突（不采用 OCR） | %d | %.1f%% |\n' % (n_conflict, 100.0 * n_conflict / n))
rep.write('| 2013 无同码、仅 OCR strict 候选 | %d | %.1f%% |\n' % (n_only_ocr, 100.0 * n_only_ocr / n))
rep.write('| **待核实（无可用值）** | **%d** | %.1f%% |\n\n' % (n_pending, 100.0 * n_pending / n))
rep.write('> 合计可用（继承 %d + 仅OCR %d）= **%d（%.1f%%）**，其余 %d 条只能标「待核实」。\n\n'
          % (n_inh, n_only_ocr, n_inh + n_only_ocr, 100.0 * (n_inh + n_only_ocr) / n, n_pending))
rep.write('## 2. 状态分布\n\n| 状态 | 条数 |\n|---|---|\n')
for k, v in cnt.most_common():
    rep.write('| %s | %d |\n' % (k, v))
rep.write('\n## 3. 用法（界面口径）\n\n')
rep.write('- 显示为「单位（待核实，继承自 2013）」；不参与任何审定金额计算。\n')
rep.write('- 与 OCR strict 冲突的 %d 条：两边都不采信，一律显示「待核实（源冲突）」。\n' % n_conflict)
rep.write('- 规则列保持「待核实」，不出继承值。\n\n')
rep.write('## 4. 数据源与复现\n\n')
rep.write('- 2024 编码：`out\\jiangxi_bq.db` 的 `bq_index`（lib=2024，%d 行，唯一编码 %d）\n' % (len(g24), n))
rep.write('- 2013 单位：`bq_item`（lib=2013）同码单位；`bq_rule.unit` 交叉核对\n')
rep.write('- OCR strict：`out\\std2024\\各册_v8\\*_项目.csv` 的 `unit_src in (strict,multi)`\n')
rep.write('- 明细：`out\\std2024\\单位继承_2013.csv`（%d 行）\n\n' % len(rows))
rep.write('```powershell\n& \'D:\\工作\\audit\\.venv\\Scripts\\python.exe\' D:\\dsh\\计价软件\\tools\\128_2024_unit_inherit.py\n```\n')
open(os.path.join(OUT, '单位继承_2013.md'), 'w', encoding='utf-8').write(rep.getvalue())
print('2024 唯一编码 %d；继承 %d (%.1f%%)；一致 %d；冲突 %d；仅OCR %d；待核实 %d'
      % (n, n_inh, 100.0 * n_inh / n, n_agree, n_conflict, n_only_ocr, n_pending))
