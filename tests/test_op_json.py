# -*- coding: utf-8 -*-
"""W3：三条编辑命令必须输出机器可读 OP_JSON（界面挂定额要解析 before/after/log_id）。"""
import json, os, re, sqlite3, subprocess, sys
import pytest

B = r'D:\dsh\计价软件'
PY = sys.executable
CLI = os.path.join(B, 'tools', 'cli.py')
CSV = os.path.join(B, 'tools', 'cli_sample', '清单与组价样例.csv')


def _run(*args):
    return subprocess.run([PY, CLI] + list(args), cwd=B, capture_output=True,
                          text=True, encoding='utf-8', errors='ignore')


def _op(out):
    m = re.search(r'^OP_JSON=(.+)$', out, re.M)
    assert m, '缺少 OP_JSON：\n' + out
    return json.loads(m.group(1))


def test_edit_commands_emit_op_json(tmp_path):
    d = str(tmp_path / 'p')
    assert _run('init', '--dir', d).returncode == 0
    assert _run('import-csv', '--dir', d, '--csv', CSV).returncode == 0
    con = sqlite3.connect(os.path.join(d, 'project.db'))
    code = con.execute('select code from boq_item limit 1').fetchone()[0]
    con.close()

    r = _run('set-composition', '--dir', d, '--code', code, '--comps', 'DE02:0.5')
    assert r.returncode == 0, r.stdout + r.stderr
    op = _op(r.stdout)
    assert op['ok'] is True and op['action'] == 'set-composition'
    assert op['item'] == code and op['log_id']
    assert isinstance(op['before'], list) and isinstance(op['after'], list)
    assert op['after'] == [['DE02', '0.5']], op['after']

    r2 = _run('revoke-edit', '--dir', d, '--kind', 'composition',
              '--id', str(op['log_id']), '--code', code)
    assert r2.returncode == 0, r2.stdout + r2.stderr
    op2 = _op(r2.stdout)
    assert op2['ok'] is True and op2['action'] == 'revoke-edit'


def test_apply_conv_failure_emits_op_json(tmp_path):
    d = str(tmp_path / 'p')
    assert _run('init', '--dir', d).returncode == 0
    assert _run('import-csv', '--dir', d, '--csv', CSV).returncode == 0
    con = sqlite3.connect(os.path.join(d, 'project.db'))
    code = con.execute('select code from boq_item limit 1').fetchone()[0]
    con.close()
    r = _run('apply-conv', '--dir', d, '--code', code, '--quota', 'DE01', '--series', '江西2017')
    assert r.returncode in (0, 4), r.stdout + r.stderr
    op = _op(r.stdout)
    assert op['action'] == 'apply-conv'
    assert op['ok'] is (r.returncode == 0), (op['ok'], r.returncode)
