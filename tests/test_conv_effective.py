# -*- coding: utf-8 -*-
"""换算必须真正影响单价（Chief 2026-11-16 裁决的钉子）。
   ① 套换算后 综合单价 必须变
   ② Δ目标费用项 == X × (k − 1)
   ③ Δ综合单价 == Δ人工 + Δ管理费 + Δ利润 + Δ附加税（2013 取费按人工计取派生费）
"""
import copy, importlib.util, os, sqlite3, subprocess, sys

B = r'D:\dsh\计价软件'
PY = sys.executable
CLI = os.path.join(B, 'tools', 'cli.py')
sys.path.insert(0, os.path.join(B, 'tools', 'engine'))


def _cli(*args):
    return subprocess.run([PY, CLI] + list(args), cwd=B, capture_output=True,
                          text=True, encoding='utf-8', errors='ignore')


def _mod():
    spec = importlib.util.spec_from_file_location('cli_mod', CLI)
    m = importlib.util.module_from_spec(spec)
    sys.argv = ['cli']
    spec.loader.exec_module(m)
    return m


def _project(tmp_path):
    d = str(tmp_path / 'p')
    _cli('init', '--dir', d, '--classification', 'sjms-04/06')
    os.makedirs(os.path.join(d, 'src'), exist_ok=True)
    csv = os.path.join(d, 'src', 'boq.csv')
    open(csv, 'w', encoding='utf-8').write(
        '编码,名称,单位,工程量,组价\n010606008001,钢梯,t,2.13,A6-29:1\n')
    _cli('import-csv', '--dir', d, '--csv', csv)
    return d


def test_conversion_changes_unit_price(tmp_path):
    m = _mod()
    d = _project(tmp_path)
    con = m._db(d)
    m._ensure_edit_schema(con)      # 换算列由编辑 schema 建（幂等）
    before = [x for x in m.compute_fee(con, '2013')['items'] if x['subs']][0]
    item_id = con.execute("select id from boq_item where code='010606008001'").fetchone()[0]
    con.execute("""insert into conversion_instance(item_id,cv_id,quota_code,status,rule_uid,
                   rule_desc,target,coef,basis_file,link_source,created_at)
                   values(?,?,?,?,?,?,?,?,?,?,datetime('now'))""",
                (item_id, 'RULE', 'A6-29', 'active', 'T1', '人工×1.5', '人工', 1.5, 'test', 'DIRECT'))
    con.commit()
    after = [x for x in m.compute_fee(con, '2013')['items'] if x['subs']][0]
    con.close()

    u0, u1 = m.D(before['unit_price']), m.D(after['unit_price'])
    assert u1 != u0, '套换算后综合单价没变：%s → %s' % (u0, u1)

    cons0, _ = m.quota_lib.consumption('A6-29')
    cons1 = copy.deepcopy(cons0)
    m._apply_rule_convs(cons1, [{'id': 1, 'rule_uid': 'T1', 'desc': '人工×1.5',
                                 'target': '人工', 'coef': '1.5'}])
    p0, p1 = m.engine.unit_price(cons0, '2013'), m.engine.unit_price(cons1, '2013')
    labor0 = [c for c in cons0 if c['kind'] == '人工'][0]['price']
    assert abs((p1['人工费'] - p0['人工费']) - m.money(labor0 * m.D('0.5'))) <= m.D('0.01')
    parts = (p1['人工费'] - p0['人工费']) + (p1['管理费'] - p0['管理费']) \
        + (p1['利润'] - p0['利润']) + (p1['附加税'] - p0['附加税'])
    assert abs((p1['金额'] - p0['金额']) - parts) <= m.D('0.01')
    # 与 compute_fee 结果对齐
    assert abs((u1 - u0) - (p1['金额'] - p0['金额'])) <= m.D('0.01'), (u1 - u0, p1['金额'] - p0['金额'])


def test_revoke_conv_impact_is_recorded(tmp_path):
    m = _mod()
    d = _project(tmp_path)
    con = m._db(d)
    m._ensure_edit_schema(con)
    item_id = con.execute("select id from boq_item where code='010606008001'").fetchone()[0]
    con.execute("""insert into conversion_instance(item_id,cv_id,quota_code,status,rule_uid,
                   rule_desc,target,coef,basis_file,link_source,created_at)
                   values(?,?,?,?,?,?,?,?,?,?,datetime('now'))""",
                (item_id, 'RULE', 'A6-29', 'active', 'T1', '人工×1.5', '人工', 1.5, 'test', 'DIRECT'))
    con.commit(); con.close()
    r = _cli('revoke-edit', '--dir', d, '--kind', 'conv')
    assert r.returncode == 0, r.stdout + r.stderr
    con = sqlite3.connect(os.path.join(d, 'project.db')); con.row_factory = sqlite3.Row
    row = con.execute("select payload from operation_log where action='revoke-conv'").fetchone()
    con.close()
    import json
    imp = json.loads(row['payload'])['impact']
    assert imp['source'] == 'recorded', imp
    assert imp['delta_amount'] is not None and float(imp['delta_amount']) < 0, imp
    assert imp['before']['amount'] != imp['after']['amount'], imp
