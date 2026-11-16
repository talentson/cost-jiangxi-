# -*- coding: utf-8 -*-
"""P0：禁止编造数字 + 口径未定不出 total。
A summarize 必须显式要 O/B；缺参即报错，不得回落常量
B 给了 O/B 时 total 必须等于 rows 逐项相加
C CLI fee 在无源工程上：其他项目=0（无源）、不出现 20000/15000/2000、不出 total
"""
import os, sqlite3, subprocess, sys
from decimal import Decimal as D
import pytest

B = r'D:\dsh\计价软件'
PY = sys.executable
sys.path.insert(0, B)
sys.path.insert(0, os.path.join(B, 'tools', 'engine'))
XLS19 = os.path.join(B, r'out\gbq4_export\19#楼室外钢梯\19#楼室外钢梯\19#楼室外钢梯.xls')


def test_summarize_requires_explicit_O_B():
    import calc_boq_poc as engine
    with pytest.raises(ValueError):
        engine.summarize('2013', D('1000'), D('300'), D('0'), D('100'))
    with pytest.raises(ValueError):
        engine.summarize('2013', D('1000'), D('300'), D('0'), D('100'), O=D('0'))


def test_summarize_identity_and_no_constants():
    """给齐 O/B/B1 → total 可由 rows 复算；B1 缺失 → C/I/K/M 一律 None、total 不出。

    第二段是 2026-11-16 新增的 B1 契约守护：B1 是总价措施与规费的基数，
    缺它时 C/I 会「一起小一点」而不报错——那正是第八个编造点（58,919.68）的形状。
    所以这里要求：缺 B1 必须显式出 None，而不是给一个看起来干净的数。
    """
    import calc_boq_poc as engine
    r = engine.summarize('2013', D('1000'), D('300'), D('0'), D('100'),
                         O=D('0'), B=D('0'), B1=D('0'), other=[])
    rows = [(c, n, D(v)) for c, n, v in r['rows']]
    body = [v for c, n, v in rows if '工程总造价' not in n]
    assert sum(body) == r['total'], (body, r['total'])
    assert r['O'] == D('0') and r['B'] == D('0')
    assert '缺源' in r, 'payload 必须带缺源字段'

    r2 = engine.summarize('2013', D('1000'), D('300'), D('0'), D('100'),
                          O=D('0'), B=D('0'), other=[])
    assert r2['total'] is None, 'B1 缺源时不得出 total（会低估 C/I，且不报错）'
    lack = ' '.join(str(x) for x in (r2.get('缺源') or []))
    assert 'B1' in lack or '单价措施人工' in lack, '缺源清单必须点名 B1：%r' % (r2.get('缺源'),)


def test_cli_fee_no_fabricated_constants(tmp_path):
    d = str(tmp_path / 'proj')
    cli = os.path.join(B, 'tools', 'cli.py')

    def run(*args, expect=0):
        r = subprocess.run([PY, cli] + list(args), cwd=B, capture_output=True,
                           text=True, encoding='utf-8', errors='ignore')
        assert r.returncode == expect, '%s rc=%d\n%s%s' % (args, r.returncode, r.stdout, r.stderr)
        return r.stdout

    run('init', '--dir', d)
    run('import-boq-xlsx', '--dir', d, '--fmt', 'gbq-xls', '--file', XLS19)
    run('add-quota', '--dir', d, '--code', '010606008001', '--quota', 'A6-29', '--content', '1')
    # 缺源拒出：按 Chief 2026-11-16 18:05 契约「1=业务拒出（缺源/计税未确认）、2=用法或输入错误」，
    # 此处期望 1（实测 rc=1）。旧写法期望 2，是契约统一前的口径。
    out = run('fee', '--dir', d, '--mode', 'quota', '--regime', '2013', expect=1)
    for bad in ('20000', '20,000', '15000', '15,000', '42000', '42,000'):
        assert bad not in out, '出现编造常量 %s：\n%s' % (bad, out)
    assert '其他项目' in out and ('无源' in out or '=0' in out.replace(' ', '')), out
    assert '口径' in out and ('待核实' in out), out
    con = sqlite3.connect(os.path.join(d, 'project.db'))
    con.row_factory = sqlite3.Row
    rows = list(con.execute('select regime,total,payload from fee_result'))
    con.close()
    assert rows, 'fee_result 应有记录（承载口径判定表与缺源说明）'
    assert rows[-1]['total'] is None, '口径未定不得写 total：%s' % rows[-1]['total']
    import json
    p = json.loads(rows[-1]['payload'])
    assert p['口径判定表'], p
    assert p['总造价状态'].startswith('未出'), p['总造价状态']


def test_compute_fee_never_returns_none_string(tmp_path):
    """返回值里的 None 不许经过 str()：否则下游每个调用方都得自己防 'None'。

    现场：cli.py:563 曾写 `"O": str(res.get("O"))`，缺源时得到字符串 'None'，
    界面判据把它判红（2026-11-16）。同类已出现三次（引擎 total、文书 payload_of、界面 B）。
    """
    import importlib.util
    cli_path = os.path.join(B, "tools", "cli.py")
    spec = importlib.util.spec_from_file_location("cli_mod", cli_path)
    m = importlib.util.module_from_spec(spec)
    sys.argv = ["cli"]
    spec.loader.exec_module(m)
    d = str(tmp_path / "p")
    subprocess.run([PY, cli_path, "init", "--dir", d], cwd=B, capture_output=True)
    subprocess.run([PY, cli_path, "import-csv", "--dir", d, "--csv",
                    os.path.join(B, "tools", "cli_sample", "清单与组价样例.csv")],
                   cwd=B, capture_output=True)
    r = m.compute_fee(m._db(d), "2013")
    bad = [k for k, v in r.items() if isinstance(v, str) and v.strip().lower() == "none"]
    assert not bad, "返回值里出现字符串 None：%s" % bad
    assert r["total"] is None, "无汇总行时 total 必须是 None 而不是数字"
