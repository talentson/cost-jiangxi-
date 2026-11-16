# -*- coding: utf-8 -*-
"""夹具上验：Δ综合单价 == Σ(cost_split.delta)（六费用项）。幂等：先清换算实例。"""
import json, os, sqlite3, subprocess, sys
from decimal import Decimal as D
B = r'D:\dsh\计价软件'; PY = sys.executable
CLI = os.path.join(B, 'tools', 'cli.py')
d = os.path.join(B, r'out\_验收\W2_合成夹具')
db = os.path.join(d, 'project.db')

def fee():
    r = subprocess.run([PY, CLI, 'fee', '--dir', d, '--mode', 'quota', '--regime', '2013'],
                       cwd=B, capture_output=True, text=True, encoding='utf-8', errors='ignore')
    assert r.returncode == 0, r.stdout + r.stderr
    c = sqlite3.connect(db); c.row_factory = sqlite3.Row
    p = json.loads(c.execute('select payload from fee_result order by id desc limit 1').fetchone()['payload'])
    c.close()
    return p

c = sqlite3.connect(db); c.execute('delete from conversion_instance'); c.commit(); c.close()
p0 = fee()
u0 = [x for x in p0['items'] if x['code'] == '010606008001'][0]['unit_price']

c = sqlite3.connect(db)
c.execute("""insert into conversion_instance(item_id,cv_id,quota_code,status,rule_uid,rule_desc,
             target,coef,basis_file,link_source,created_at)
             values((select id from boq_item where code='010606008001'),'RULE','A6-29','active',
                    'T1','人工x1.5','人工',1.5,'t','DIRECT',datetime('now'))""")
c.commit(); c.close()
p1 = fee()
it = [x for x in p1['items'] if x['code'] == '010606008001'][0]
u1 = it['unit_price']
sb = [s for s in it['subs'] if s['quota'] == 'A6-29'][0]

print('清单单价 前/后 = %s / %s ｜ Δ = %s' % (u0, u1, D(str(u1)) - D(str(u0))))
print('cost_split（A6-29 子目）：')
tot = D(0)
for k, v in sb['cost_split'].items():
    print('  %-4s 前 %-10s 后 %-10s 增量 %s' % (k, v['before'], v['after'], v['delta']))
    tot += D(v['delta'])
print('Σ增量 = %s ｜ cost_split_sum_delta = %s' % (tot, sb['cost_split_sum_delta']))
d_tot = D(str(u1)) - D(str(u0))
print('\n判据 ΔU == Σ增量：', 'PASS' if abs(d_tot - tot) <= D('0.01') else 'FAIL', '（Δ=%s Σ=%s）' % (d_tot, tot))
