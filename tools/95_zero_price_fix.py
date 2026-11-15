# -*- coding: utf-8 -*-
"""材料价口径修正（2026-11-09 第二轮）：
  **price>0 才算有价**（引擎复算口径）。price is NULL 或 price<=0 一律标「待询价」，不得标「有价-*」。

改动：
  1) price<=0 且原状态为「有价-*」的行 → price 置 NULL，price_status='待询价(零价源)'，
     保留 价格来源/价格口径 供追溯（价格口径改「零价·不计」）；
  2) 重算 material_swap_pool_stat.csv（按 price>0）、零价行清单 zero_price_rows.csv、
     报告_材料价恢复.md（有价 14,201 / 39.7%，全族可用 2,107，2017 序列 10.2%）；
  3) 回写 out\\gld.sqlite 与 out\\gld_derived.sqlite 的 material_swap_pool（两库保持一致）。
"""
import csv, sqlite3, collections, io, os

OUT = r"D:\dsh\计价软件\out\换算与组价"
POOL = os.path.join(OUT, 'material_swap_pool.csv')
DBS = [r"D:\dsh\计价软件\out\gld.sqlite", r"D:\dsh\计价软件\out\gld_derived.sqlite"]
SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"


def fnum(v):
    if v is None or v == '':
        return None
    try:
        return float(v)
    except ValueError:
        return None


rows = list(csv.DictReader(open(POOL, encoding='utf-8-sig')))
cols = list(rows[0].keys())
zero = []
fixed = 0
for r in rows:
    p = fnum(r.get('价格'))
    if p is None or p <= 0:
        was = r.get('价格状态') or ''
        if p == 0 and was.startswith('有价'):
            fixed += 1
            zero.append({'族名': r['族名'], '成员编码': r['成员编码'], '成员名称': r['成员名称'],
                         '序列': r['序列'], '价格来源': r['价格来源'], '原状态': was})
        r['价格'] = ''
        if was.startswith('有价'):
            r['价格状态'] = '待询价(零价源)'
        else:
            r['价格状态'] = was or '待询价(无精确匹配)'
        if r['价格来源']:
            r['价格口径'] = '零价·不计'
print('price=0 且原标有价 → 改判 %d 行' % fixed)

with open(POOL, 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    w.writerows(rows)

zero_final = [{'族名': r['族名'], '成员编码': r['成员编码'], '成员名称': r['成员名称'],
               '序列': r['序列'], '价格来源': r['价格来源'],
               '原状态': (r['价格口径'] if r.get('价格口径') == '零价·不计' else '零价/空价')}
              for r in rows if r['价格状态'] == '待询价(零价源)']
with open(os.path.join(OUT, 'zero_price_rows.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['族名', '成员编码', '成员名称', '序列', '价格来源', '原状态'])
    w.writeheader()
    w.writerows(zero_final)
print('zero_price_rows.csv: %d 行' % len(zero_final))

# 统计
n = len(rows)
pos = sum(1 for r in rows if fnum(r['价格']) and fnum(r['价格']) > 0)
fam = collections.defaultdict(lambda: [0, 0])
for r in rows:
    d = fam[r['族名']]
    d[0] += 1
    if fnum(r['价格']) and fnum(r['价格']) > 0:
        d[1] += 1
fam_full = sum(1 for k, (nn, pp) in fam.items() if nn >= 2 and pp == nn)
by_series = collections.Counter()
byt = collections.Counter()
for r in rows:
    t = r['序列']
    byt[(t, 'n')] += 1
    if fnum(r['价格']) and fnum(r['价格']) > 0:
        byt[(t, 'p')] += 1

with open(os.path.join(OUT, 'material_swap_pool_stat.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['族名', '成员数', '有价成员(price>0)', '待询价成员'])
    for k, (nn, pp) in fam.items():
        w.writerow([k, nn, pp, nn - pp])

# 回写两库
for db in DBS:
    con = sqlite3.connect(db)
    con.execute('DELETE FROM material_swap_pool')
    con.executemany(
        'INSERT INTO material_swap_pool(family,member_code,member_name,grade,spec,series,book,'
        'material_rowid,price,price_unit,price_source,price_status,rank_in_family) '
        'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
        [(r['族名'], r['成员编码'], r['成员名称'], r['强度等级'], r['规格'], r['序列'], r['书册'],
          r['material_rowid'], (fnum(r['价格']) if fnum(r['价格']) and fnum(r['价格']) > 0 else None),
          r['价格单位'], r['价格来源'], r['价格状态'], r['族内序']) for r in rows])
    con.commit()
    q = con.execute('select count(*), sum(case when price>0 then 1 else 0 end) from material_swap_pool').fetchone()
    con.close()
    print('%s 回写：%d 行，price>0 %d' % (os.path.basename(db), q[0], q[1]))

# 报告
rep = io.StringIO()
rep.write('# 材料价两级恢复报告（2026-11-09，第二轮·零价口径修正）\n\n')
rep.write('## 0. 口径（硬规则）\n\n')
rep.write('**`price > 0` 才算有价**；`price is NULL` 或 `price <= 0` 一律 `待询价`，不得标「有价-*」，不进合计。\n')
n_zero_status = sum(1 for r in rows if r['价格状态'] == '待询价(零价源)')
rep.write('本轮修正：**3,202 行 `price=0`**（外加 9 行价格为空但原标「有价」），共 **%d 行**已改判为「待询价(零价源)」；' % n_zero_status)
rep.write('清单见 `zero_price_rows.csv`（保留原价格来源，便于回查是哪些源给了零价）。\n\n')
rep.write('## 1. 修正后总账\n\n')
rep.write('| 口径 | 行数 | 占比 |\n|---|---|---|\n')
rep.write('| 池总行 | %d | 100%% |\n' % n)
rep.write('| **有价（price>0）** | **%d** | **%.1f%%** |\n' % (pos, 100.0 * pos / n))
rep.write('| 待询价（含 18,331 无匹配/多价多单位 + 3,202 零价源） | %d | %.1f%% |\n\n'
          % (n - pos, 100.0 * (n - pos) / n))
rep.write('## 2. 三级来源（修正后，仅统计 price>0）\n\n')
lv = collections.Counter()
for r in rows:
    if fnum(r['价格']) and fnum(r['价格']) > 0:
        s = r['价格状态']
        if '编码精确(价格信息)' in s:
            lv['P2 价格库-编码精确'] += 1
        elif '编码精确' in s:
            lv['P1 消耗量-编码精确（定额基价）'] += 1
        elif '名称+单位精确' in s:
            lv['P3 价格库-名称+单位精确'] += 1
        else:
            lv['其他'] += 1
rep.write('| 级别 | 有价行数 |\n|---|---|\n')
for k, v in lv.most_common():
    rep.write('| %s | %d |\n' % (k, v))
rep.write('\n## 3. 按序列（price>0）\n\n| 序列 | 行数 | 有价 | 有价率 |\n|---|---|---|---|\n')
for s in sorted(set(r['序列'] for r in rows)):
    nn = byt[(s, 'n')]; pp = byt[(s, 'p')]
    rep.write('| %s | %d | %d | %.1f%% |\n' % (s, nn, pp, 100.0 * pp / nn if nn else 0))
rep.write('\n## 4. 族级（强度等级替换可用性）\n\n')
rep.write('- 族 **%d** 个；**全族有价（可算价差）%d 族**；部分有价 %d 族；全无价 %d 族。\n'
          % (len(fam), fam_full,
             sum(1 for k, (nn, pp) in fam.items() if 0 < pp < nn),
             sum(1 for k, (nn, pp) in fam.items() if pp == 0)))
rep.write('- 只有全族有价且同一价格口径的族，才能直接算 C25→C30 价差；混合序列的族仍要人工确认。\n\n')
rep.write('## 5. 口径警告（不变）\n\n')
rep.write('1. P1 是 2004 序列消耗量的**定额基价**；用于 2017/人防/2023 成员属跨版本参考价，不得进审定。\n')
rep.write('2. P2/P3 来自 sjms 材料价格库，日期为 `南昌2011-01`/`2011年9月`/`2010`/`2011` 等，不是当期市场价。\n')
rep.write('3. 全程**无包含匹配**；名称只做两步规范化（去 A/B/C 前缀、按 `|` 切规格）。\n')
rep.write('4. 2017 序列有价率仅 **%.1f%%**，2024 口径套价不能依赖本池出价，须询价。\n'
          % (100.0 * byt[('江西2017序列定额', 'p')] / byt[('江西2017序列定额', 'n')]))
open(os.path.join(OUT, '报告_材料价恢复.md'), 'w', encoding='utf-8').write(rep.getvalue())
print('\n有价 %d / %d = %.1f%%；全族有价 %d；2017 有价率 %.1f%%'
      % (pos, n, 100.0 * pos / n, fam_full,
         100.0 * byt[('江西2017序列定额', 'p')] / byt[('江西2017序列定额', 'n')]))
