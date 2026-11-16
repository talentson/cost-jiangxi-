# -*- coding: utf-8 -*-
"""编制闭环第一段：真实定额码 → 子目单价 → 清单合价。
① quota_lib 读 out\\sjms_quota.sqlite（只读）给出基价拆分与单位系数
② compute_fee 对 MISS 的定额码回落到真实库，仍调 engine.unit_price（不新写计算核心）
③ 恒等式：清单合价 = Σ(子目单价 × 子目工程量)，逐行相等
"""
import os, sqlite3, subprocess, sys
import pytest

B = r'D:\dsh\计价软件'
PY = sys.executable
sys.path.insert(0, B)
XLS19 = os.path.join(B, r'out\gbq4_export\19#楼室外钢梯\19#楼室外钢梯\19#楼室外钢梯.xls')


def test_quota_lib_lookup():
    from tools.engine import quota_lib
    q = quota_lib.lookup('A6-29')
    assert q is not None, 'A6-29 应能查到'
    assert q['name'].startswith('钢梯子制作'), q['name']
    assert float(q['unit_factor']) == 1.0
    assert abs(float(q['base']) - 5246.48) < 0.01, q['base']
    parts = float(q['labor']) + float(q['material']) + float(q['machine'])
    assert abs(parts - float(q['base'])) < 0.02, '基价应等于人材机之和'


def test_quota_lib_unknown_code():
    from tools.engine import quota_lib
    assert quota_lib.lookup('NO-SUCH-CODE') is None


def test_closed_loop_identity(tmp_path):
    """import → add-quota → fee --mode quota：逐行 合价 = 单价 × 工程量。"""
    d = str(tmp_path / 'proj')
    cli = os.path.join(B, 'tools', 'cli.py')

    def run(*args, expect=0):
        r = subprocess.run([PY, cli] + list(args), cwd=B, capture_output=True,
                           text=True, encoding='utf-8', errors='ignore')
        assert r.returncode == expect, '%s rc=%d：\n%s%s' % (args, r.returncode, r.stdout, r.stderr)
        return r.stdout

    run('init', '--dir', d)
    run('import-boq-xlsx', '--dir', d, '--fmt', 'gbq-xls', '--file', XLS19)
    # 真实定额：钢梯制作 A6-29、钢梯安装 A6-157、铁件 A4-476
    run('add-quota', '--dir', d, '--code', '010606008001', '--quota', 'A6-29', '--content', '1')
    run('add-quota', '--dir', d, '--code', '010606008001', '--quota', 'A6-157', '--content', '1')
    run('add-quota', '--dir', d, '--code', '010516002001', '--quota', 'A4-476', '--content', '1')
    # 缺源拒出：按 Chief 2026-11-16 18:05 契约「1=业务拒出、2=用法/输入错误」，
    # 此处期望 1（实测 rc=1）。旧写法期望 2，是契约统一前的口径。
    out = run('fee', '--dir', d, '--mode', 'quota', expect=1)
    assert 'FEE_RESULT=TOTAL_UNVERIFIED' in out, out
    assert '口径待核实' in out, out
    con = sqlite3.connect(os.path.join(d, 'project.db'))
    items = list(con.execute('select code,name,qty from boq_item order by id'))
    n_sub = con.execute('select count(*) from boq_subitem').fetchone()[0]
    con.close()
    assert n_sub == 3, n_sub
    assert 'unmatched' not in out.lower() or '定额码不在引擎库' not in out, out
    # 恒等式：由 compute_fee 的 items 逐行验（同一实现，不另算）
    import importlib.util
    spec = importlib.util.spec_from_file_location('cli', cli)
    m = importlib.util.module_from_spec(spec)
    sys.argv = ['cli']
    spec.loader.exec_module(m)
    con = m._db(d)
    r = m.compute_fee(con, '2013')
    con.close()
    priced = [it for it in r['items'] if it.get('subs')]
    assert len(priced) == 2, [(x['code'], x.get('unit_price')) for x in r['items']]
    for it in priced:
        qty = float(it['qty'])
        up = float(it['unit_price'])
        amt = float(it['amount'])
        assert abs(up * qty - amt) <= 0.01, (it['code'], up, qty, amt)
        sub_sum = sum(float(s['amount']) for s in it['subs'])
        assert abs(sub_sum - amt) <= 0.02, (it['code'], sub_sum, amt)
    assert float(r['A']) > 0, r['A']
