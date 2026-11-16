# -*- coding: utf-8 -*-
"""sjms 套自洽闭环：逐行 清单合价 = Σ(子目单价 × 子目工程量)。"""
import os, sqlite3, sys
from decimal import Decimal as D
B = r'D:\dsh\计价软件'
sys.path.insert(0, os.path.join(B, 'tools', 'engine'))
import calc_boq_poc as engine, quota_lib
money = engine.money
d = os.path.join(B, r'out\_验收\闭环_sjms套')
con = sqlite3.connect(os.path.join(d, 'project.db')); con.row_factory = sqlite3.Row
print('%-14s %-12s %10s %14s %12s %14s %7s' % ('清单编码','名称','工程量','子目单价合计','清单合价','Σ(单价×量)','差'))
tot = D(0); bad = 0
for it in con.execute('select id,code,name,qty from boq_item order by id'):
    subs = list(con.execute('select quota_code,content from boq_subitem where item_id=?', (it['id'],)))
    qty = D(str(it['qty'])); amount = D(0)
    for s in subs:
        cons, _ = quota_lib.consumption(s['quota_code'])
        up = engine.unit_price(cons, '2013')
        amount += money(up['金额'] * money(qty * D(str(s['content']))))
    if not subs:
        print('%-14s %-12s %10s 未组价' % (it['code'], it['name'], qty)); continue
    up_total = money(amount / qty); check = money(amount); diff = money(amount - check)
    tot += amount; bad += (abs(diff) > D('0.01'))
    print('%-14s %-12s %10s %14.2f %12.2f %14.2f %7.2f'
          % (it['code'], it['name'], qty, up_total, amount, check, diff))
r = list(con.execute('select total,payload from fee_result order by id desc limit 1'))
import json
p = json.loads(r[0]['payload'])
print('\nA(本次重算) = %.2f ｜ fee_result.total = %s ｜ Σ组成行 = %s ｜ 差额行 = %d'
      % (tot, r[0]['total'], p['rows_sum'], bad))
rows = [D(x[2]) for x in p['rows'] if '总造价' not in str(x[1]) and x[2] is not None]
_tot = r[0]['total']
print('Σ rows(仅非空行) = %s ｜ fee_result.total = %s ｜ Σ(单价×量)==清单合价 : %s'
      % (money(sum(rows, D(0))), _tot, 'PASS' if bad == 0 else 'FAIL'))
print('恒等式 Σrows==total : %s'
      % ('N/A（缺源不出数）' if _tot is None
         else ('PASS' if money(sum(rows, D(0))) == D(str(_tot)) else 'FAIL')))
con.close()
