# -*- coding: utf-8 -*-
"""读数：夹具的差额分解是否可验算（C+I+K == total − (A+B+O)）。"""
import json, sqlite3
from decimal import Decimal as D
p = r'out\_验收\W2_合成夹具\project.db'
con = sqlite3.connect(p); con.row_factory = sqlite3.Row
r = con.execute('select total,payload from fee_result order by id desc limit 1').fetchone()
p2 = json.loads(r['payload']); con.close()
print('A=%s B=%s O=%s total=%s' % (p2['A'], p2['B'], p2['O'], r['total']))
gap = D(str(r['total'])) - (D(p2['A']) + D(p2['B']) + D(p2['O']))
print('差额(A+B+O → total) =', gap)
detail = p2.get('差额分解') or {}
s = D(0)
for k, v in detail.items():
    print('  %-12s 基数 %-12s 费率/构成 %-40s 金额 %s' % (k, v.get('基数'), v.get('构成') or v.get('费率'), v.get('金额')))
    s += D(str(v['金额']))
print('Σ明细 =', s, '｜ 与差额一致:', s == gap)
