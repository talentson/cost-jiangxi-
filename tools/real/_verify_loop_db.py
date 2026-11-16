# -*- coding: utf-8 -*-
import sqlite3, os
d = r'out\_验收\闭环_19#钢梯'
con = sqlite3.connect(os.path.join(d, 'project.db')); con.row_factory = sqlite3.Row
print('== project_summary ==')
for r in con.execute('select label,amount,src from project_summary order by id'):
    print('  %-40s %12s  %s' % (r['label'], r['amount'], r['src']))
print('\n== fee_result ==')
for r in con.execute('select * from fee_result'):
    k = r.keys()
    print('  ', {x: r[x] for x in k if x in ('id','regime','total','A','A1','A2')})
print('\n== 逐行恒等式（清单合价 = Σ 子目单价×子目工程量）==')
q = """select i.code, i.name, i.qty from boq_item i order by i.id"""
for it in con.execute(q):
    subs = list(con.execute("select quota_code, content from boq_subitem where item_id=(select id from boq_item where code=?)", (it['code'],)))
    if not subs: 
        print('  %-14s %-10s 未组价' % (it['code'], it['name'])); continue
    print('  %-14s %-10s qty=%-10s 子目=%s' % (it['code'], it['name'], it['qty'], [s['quota_code'] for s in subs]))
con.close()
print('\n== 取费口径：措施/其他 从哪来 ==')
src = open(r'tools\engine\calc_boq_poc.py', encoding='utf-8').read().splitlines()
for i in range(384, 425): print('%4d %s' % (i+1, src[i].rstrip()[:140]))
