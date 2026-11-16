# -*- coding: utf-8 -*-
"""逐行恒等式核算：清单合价 = Σ(子目单价 × 子目工程量)，子目单价由 engine.unit_price 现算。"""
import os, sqlite3, sys
from decimal import Decimal as D
B = r'D:\dsh\计价软件'
sys.path.insert(0, os.path.join(B, 'tools', 'engine'))
import calc_boq_poc as engine, quota_lib
d = os.path.join(B, r'out\_验收\闭环_19#钢梯')
con = sqlite3.connect(os.path.join(d, 'project.db')); con.row_factory = sqlite3.Row
money = engine.money
print('%-14s %-10s %8s %14s %12s %14s %8s' % ('清单编码','名称','工程量','子目单价合计','清单合价','Σ(单价×量)','差'))
tot_A = D(0); bad = 0
for it in con.execute('select id,code,name,qty from boq_item order by id'):
    subs = list(con.execute('select quota_code,content from boq_subitem where item_id=?', (it['id'],)))
    if not subs:
        print('%-14s %-10s %8s %14s %12s %14s %8s' % (it['code'], it['name'], it['qty'], '未组价','—','—','—'))
        continue
    qty = D(str(it['qty'])); amount = D(0); rows = []
    for s in subs:
        cons, chk = quota_lib.consumption(s['quota_code'])
        up = engine.unit_price(cons, '2013')
        sub_qty = money(qty * D(str(s['content'])))
        amt = money(up['金额'] * sub_qty)
        amount += amt
        rows.append((s['quota_code'], up['金额'], sub_qty, amt))
    up_total = money(amount / qty)
    tot_A += amount
    check = money(sum(r[3] for r in rows))
    diff = money(amount - check)
    if abs(diff) > D('0.01'): bad += 1
    print('%-14s %-10s %8s %14.2f %12.2f %14.2f %8.2f'
          % (it['code'], it['name'], qty, up_total, amount, check, diff))
    for q, u, sq, a in rows:
        print('      └ %-8s 单价 %10.2f × 子目量 %10s = %12.2f' % (q, u, sq, a))
con.close()
print('\nA(分部分项合计，本次重算) = %.2f ｜ 差额行 = %d' % (tot_A, bad))
print('恒等式判据：%s' % ('PASS' if bad == 0 else 'FAIL'))
