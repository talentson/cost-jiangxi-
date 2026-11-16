# -*- coding: utf-8 -*-
"""合并夹具上的换算前后单价（证明这份夹具能验精确判据）。"""
import json, os, sqlite3, subprocess, sys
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

p0 = fee()
def sub(p, code):
    it = [x for x in p['items'] if x['code'] == code][0]
    return it['unit_price'], [(s['quota'], s['unit_price']) for s in it['subs']]

u0, s0 = sub(p0, '010606008001')
print('换算前：清单单价 %s ｜ 子目 %s' % (u0, s0))

c = sqlite3.connect(db)
c.execute("""insert into conversion_instance(item_id,cv_id,quota_code,status,rule_uid,rule_desc,
             target,coef,basis_file,link_source,created_at)
             values((select id from boq_item where code='010606008001'),'RULE','A6-29','active',
                    'T1','人工x1.5','人工',1.5,'t','DIRECT',datetime('now'))""")
c.commit(); c.close()

p1 = fee()
u1, s1 = sub(p1, '010606008001')
print('换算后：清单单价 %s ｜ 子目 %s' % (u1, s1))
tr = [t for t in [x for x in p1['items'] if x['code']=='010606008001'][0]['subs'][0]['traces']
      if t.get('类型') == '系数换算']
print('payload 里的换算轨迹 =', {k: tr[0].get(k) for k in ('对象','前','后','系数')} if tr else '无')
print('\n判据：清单单价必须变 →', 'PASS' if u1 != u0 else 'FAIL', '｜ Δ=%s' % (float(u1) - float(u0)))
