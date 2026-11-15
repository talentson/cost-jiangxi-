# -*- coding: utf-8 -*-
"""逐本取石屑行：info_price/budget/diff_price/qty/diff_amount/status/scope，并复算一致性。只读。"""
import os, glob, json, time
root = r'out\projects\real'
rows = []
for f in glob.glob(os.path.join(root, '**', '表-05_*.json'), recursive=True):
    if '_变体' in f: continue
    d = json.load(open(f, encoding='utf-8'))
    bk = os.path.basename(os.path.dirname(os.path.dirname(f)))
    mt = time.strftime('%H:%M:%S', time.localtime(os.stat(f).st_mtime))
    for x in (d.get('行') or []):
        if str(x.get('name') or '').strip() != '石屑': continue
        rows.append((mt, bk, x.get('unit'), x.get('qty'), x.get('budget_price'), x.get('info_price'),
                     x.get('diff_price'), x.get('diff_amount'), x.get('status'), x.get('info_scope'), x.get('unit_src')))
rows.sort()
print('%-9s %-12s %4s %12s %8s %9s %9s %13s %-22s %s' % ('mtime','本','单位','qty','基期','信息价','单价差','价差合计','状态','口径'))
for r in rows:
    print('%-9s %-12s %4s %12s %8s %9s %9s %13s %-22s %s' % r[:10])
print('\n石屑行数 =', len(rows))
# 复算：diff_price × qty == diff_amount ?
bad = []
for mt, bk, u, q, bp, ip, dp, da, st, sc, us in rows:
    try:
        calc = round(float(dp) * float(q), 2)
        if abs(calc - float(da)) > 0.01: bad.append((bk, dp, q, da, calc))
    except Exception as e:
        bad.append((bk, 'ERR', e, '', ''))
print('单价差×qty 与 价差合计 不符 =', len(bad))
for b in bad: print('  ', b)
