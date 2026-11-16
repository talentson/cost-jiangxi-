# -*- coding: utf-8 -*-
"""验证：真实库上套换算后单价必须变，且 ΔU = X × (k − 1)。"""
import importlib.util, sqlite3, sys
sys.path.insert(0, r'tools\engine')
B = r'D:\dsh\计价软件'
spec = importlib.util.spec_from_file_location('cli', B + r'\tools\cli.py')
m = importlib.util.module_from_spec(spec); sys.argv = ['cli']
spec.loader.exec_module(m)
d = B + r'\out\_验收\W3_impact\project.db'
con = m._db(B + r'\out\_验收\W3_impact')

# 复位：清掉旧换算与旧日志影响
con.execute("delete from conversion_instance")
con.commit()

r1 = m.compute_fee(con, '2013')
it1 = [x for x in r1['items'] if x['code'] == '010606008001'][0]
print('换算前 unit_price =', it1['unit_price'], '｜ amount =', it1['amount'])
cons0, _ = m.quota_lib.consumption('A6-29')
labor = [c for c in cons0 if c['kind'] == '人工'][0]['price']
print('A6-29 人工单价（每定额单位）=', labor)

item_id = con.execute("select id from boq_item where code='010606008001'").fetchone()[0]
con.execute("""insert into conversion_instance(item_id,cv_id,quota_code,status,rule_uid,rule_desc,target,coef,basis_file,link_source,created_at)
               values(?,?,?,?,?,?,?,?,?,?,datetime('now'))""",
            (item_id, 'RULE', 'A6-29', 'active', 'TEST-1', '人工×1.5（验证用）', '人工', 1.5, 'test', 'DIRECT'))
con.commit()

r2 = m.compute_fee(con, '2013')
it2 = [x for x in r2['items'] if x['code'] == '010606008001'][0]
print('换算后 unit_price =', it2['unit_price'], '｜ amount =', it2['amount'])
tr = [t for t in it2['subs'][0]['traces'] if t['类型'] == '系数换算']
print('换算轨迹 =', tr)
con.close()

u1, u2 = float(it1['unit_price']), float(it2['unit_price'])
expect = float(labor) * 0.5
print('\nΔU 实测 =', round(u2 - u1, 4), '｜ 期望 人工 × (k−1) =', round(expect, 4))
print('判据：', 'PASS' if abs((u2 - u1) - expect) <= 0.01 else 'FAIL')
