# -*- coding: utf-8 -*-
"""把 ΔU == Σ(cost_split.delta) 固化成用例。"""
p = r'tests\test_payload_subs.py'
s = open(p, encoding='utf-8-sig').read()
if 'test_cost_split_sums_to_unit_price_delta' not in s:
    s += '''

def test_cost_split_sums_to_unit_price_delta(tmp_path):
    """精确判据第三条：Δ综合单价 == Σ(六费用项增量)。

    这一条此前不可验（traces 只给目标费用项前后值），2026-11-16 引擎把
    cost_split{人工/材料/机械/管理费/利润/附加税 × before/after/delta} 写进 payload 才成立。
    """
    d = _proj(tmp_path)
    _run('fee', '--dir', d, '--mode', 'quota', '--regime', '2013')
    u0 = [x for x in _payload(d)['items'] if x['code'] == '010606008001'][0]['unit_price']

    con = sqlite3.connect(os.path.join(d, 'project.db'))
    con.execute("""insert into conversion_instance(item_id,cv_id,quota_code,status,rule_uid,
                   rule_desc,target,coef,basis_file,link_source,created_at)
                   values(1,'RULE','A6-29','active','T1','人工x1.5','人工',1.5,'t','DIRECT',
                          datetime('now'))""")
    con.commit(); con.close()
    _run('fee', '--dir', d, '--mode', 'quota', '--regime', '2013')
    it = [x for x in _payload(d)['items'] if x['code'] == '010606008001'][0]
    sb = [x for x in it['subs'] if x['quota'] == 'A6-29'][0]

    from decimal import Decimal as D
    total = sum(D(v['delta']) for v in sb['cost_split'].values())
    assert abs(D(it['unit_price']) - D(u0) - total) <= D('0.01'), \\
        (it['unit_price'], u0, total)
    assert D(sb['cost_split_sum_delta']) == total
    # 目标费用项必须按 X×(k−1) 变
    labor = sb['cost_split']['人工']
    assert abs((D(labor['after']) - D(labor['before'])) - D(labor['before']) * D('0.5')) <= D('0.01')
'''
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('用例已加')
