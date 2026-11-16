# -*- coding: utf-8 -*-
"""W3：payload 必须带 items[].subs[].traces（精确判据对象）；convert 必须带 price_unchanged；
   impact.reason_code 只许枚举值。"""
import json, os, re, sqlite3, subprocess, sys

B = r'D:\dsh\计价软件'
PY = sys.executable
CLI = os.path.join(B, 'tools', 'cli.py')
REASON_CODES = {"NOT_CONSUMED", "NO_AFTER", "NO_BASE", "NO_X_ITEM", "UNKNOWN"}


def _run(*a):
    return subprocess.run([PY, CLI] + list(a), cwd=B, capture_output=True,
                          text=True, encoding='utf-8', errors='ignore')


def _op(out):
    m = re.search(r'^OP_JSON=(.+)$', out, re.M)
    return json.loads(m.group(1)) if m else None


def _proj(tmp_path):
    d = str(tmp_path / 'p')
    _run('init', '--dir', d, '--classification', 'sjms-04/06')
    os.makedirs(os.path.join(d, 'src'), exist_ok=True)
    csv = os.path.join(d, 'src', 'boq.csv')
    open(csv, 'w', encoding='utf-8').write(
        '编码,名称,单位,工程量,组价\n010606008001,钢梯,t,2.13,A6-29:1\n')
    _run('import-csv', '--dir', d, '--csv', csv)
    _run('oplog', '--dir', d)          # 建编辑 schema
    return d


def _payload(d):
    con = sqlite3.connect(os.path.join(d, 'project.db')); con.row_factory = sqlite3.Row
    row = con.execute('select payload from fee_result order by id desc limit 1').fetchone()
    con.close()
    return json.loads(row['payload']) if row else None


def test_payload_has_subs_and_traces(tmp_path):
    d = _proj(tmp_path)
    _run('fee', '--dir', d, '--mode', 'quota', '--regime', '2013')
    p = _payload(d)
    it = [x for x in p['items'] if x['subs']][0]
    sb = it['subs'][0]
    assert set(['quota', 'content', 'unit_price', 'amount', 'traces']) <= set(sb)
    assert sb['traces'] and any('真实定额库' in str(t.get('类型')) for t in sb['traces'])


def test_conversion_trace_is_readable_from_payload(tmp_path):
    """换算生效的证据必须能从库里读到，不能只靠 stdout 首次输出。"""
    d = _proj(tmp_path)
    con = sqlite3.connect(os.path.join(d, 'project.db'))
    con.execute("""insert into conversion_instance(item_id,cv_id,quota_code,status,rule_uid,
                   rule_desc,target,coef,basis_file,link_source,created_at)
                   values(1,'RULE','A6-29','active','T1','人工x1.5','人工',1.5,'t','DIRECT',
                          datetime('now'))""")
    con.commit(); con.close()
    _run('fee', '--dir', d, '--mode', 'quota', '--regime', '2013')
    p = _payload(d)
    tr = [t for t in p['items'][0]['subs'][0]['traces'] if t.get('类型') == '系数换算']
    assert tr, 'payload 里没有系数换算轨迹'
    assert tr[0]['前'] == '744.48' and tr[0]['后'] == '1116.72' and tr[0]['系数'] == '1.5'


def test_convert_declares_price_unchanged(tmp_path):
    d = _proj(tmp_path)
    r = _run('convert', '--dir', d, '--code', '010606008001', '--cv', 'CV-01')
    assert r.returncode == 0, r.stdout + r.stderr
    op = _op(r.stdout)
    assert op and op['price_unchanged'] is True, op
    assert 'fee' in op['hint']


def test_impact_reason_code_enum(tmp_path):
    d = _proj(tmp_path)
    _run('revoke-edit', '--dir', d, '--kind', 'composition', '--code', '010606008001')
    con = sqlite3.connect(os.path.join(d, 'project.db')); con.row_factory = sqlite3.Row
    row = con.execute("select payload from operation_log where action='revoke-composition'").fetchone()
    con.close()
    imp = json.loads(row['payload'])['impact']
    assert imp['source'] == 'unrecorded'
    assert imp['reason_code'] in REASON_CODES, imp
    assert imp['reason_code'] == 'NO_AFTER'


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
    assert abs(D(it['unit_price']) - D(u0) - total) <= D('0.01'), \
        (it['unit_price'], u0, total)
    assert D(sb['cost_split_sum_delta']) == total
    # 目标费用项必须按 X×(k−1) 变
    labor = sb['cost_split']['人工']
    assert abs((D(labor['after']) - D(labor['before'])) - D(labor['before']) * D('0.5')) <= D('0.01')
