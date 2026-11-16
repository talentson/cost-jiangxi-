# -*- coding: utf-8 -*-
"""impact schema 测试：五个 action 必须写 impact；source 只许 recorded/unrecorded；
   recorded 必有可相减的前后金额，unrecorded 必须带 note 且 delta 为 None。"""
import json, os, sqlite3, subprocess, sys

B = r'D:\dsh\计价软件'
PY = sys.executable
CLI = os.path.join(B, 'tools', 'cli.py')


def _run(*args):
    return subprocess.run([PY, CLI] + list(args), cwd=B, capture_output=True,
                          text=True, encoding='utf-8', errors='ignore')


def _logs(d):
    con = sqlite3.connect(os.path.join(d, 'project.db'))
    con.row_factory = sqlite3.Row
    out = [(r['id'], r['action'], json.loads(r['payload'] or '{}'))
           for r in con.execute('select id,action,payload from operation_log order by id')]
    con.close()
    return out


def _project(tmp_path):
    d = str(tmp_path / 'p')
    _run('init', '--dir', d, '--classification', 'sjms-04/06')
    os.makedirs(os.path.join(d, 'src'), exist_ok=True)
    csv = os.path.join(d, 'src', 'boq.csv')
    open(csv, 'w', encoding='utf-8').write(
        '编码,名称,单位,工程量,组价\n010606008001,钢梯,t,2.13,A6-29:1|A6-157:1\n')
    _run('import-csv', '--dir', d, '--csv', csv)
    return d


def test_set_composition_records_delta(tmp_path):
    d = _project(tmp_path)
    r = _run('set-composition', '--dir', d, '--code', '010606008001', '--comps', 'A6-29:1')
    assert r.returncode == 0, r.stdout + r.stderr
    (_i, _a, p), = _logs(d)
    imp = p['impact']
    assert imp['source'] == 'recorded'
    assert imp['before']['amount'] == '13323.28' and imp['after']['amount'] == '11827.06'
    assert float(imp['delta_amount']) == -1496.22
    assert 'engine_recalc' in imp['basis']


def test_revoke_marks_unrecorded_with_note(tmp_path):
    d = _project(tmp_path)
    _run('set-composition', '--dir', d, '--code', '010606008001', '--comps', 'A6-29:1')
    r = _run('revoke-edit', '--dir', d, '--kind', 'composition', '--code', '010606008001')
    assert r.returncode == 0, r.stdout + r.stderr
    logs = _logs(d)
    actions = [a for _i, a, _p in logs]
    assert actions == ['set-composition', 'revoke-composition'], actions
    imp = logs[-1][2]['impact']
    assert imp['source'] == 'unrecorded'
    assert imp['delta_amount'] is None
    assert imp.get('note'), 'unrecorded 必须写明为什么记不到'


def test_every_log_has_impact_or_legacy():
    """存量日志：必须带 impact，或显式标 legacy（旧记录不追补、不推定）。"""
    d = os.path.join(B, r'out\projects\real\白改黑-合盛路')
    if not os.path.exists(os.path.join(d, 'project.db')):
        return
    for _i, action, p in _logs(d):
        assert 'impact' in p or p.get('legacy') or action.startswith('replay'), \
            '日志缺 impact 且未标 legacy：%s' % action
