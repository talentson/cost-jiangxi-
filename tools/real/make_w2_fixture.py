# -*- coding: utf-8 -*-
"""W2 合成夹具：只插入两行汇总（标 synthetic_fixture），验「有源 → 出数」。
判据：
  ① O/B 来源 = 有源（sources）
  ② fee_result.total 非 None，且 Σ组成行 == total
  ③ TOTAL_GATE=PASS，exit 0
  ④ payload 口径判定 = 已判定（构建指定）—— 只表示试算口径声明，不代表工程判定
"""
import os, shutil, sqlite3, subprocess, sys, json

B = r'D:\dsh\计价软件'
PY = sys.executable
CLI = os.path.join(B, 'tools', 'cli.py')
D = os.path.join(B, r'out\_验收\W2_合成夹具')


def run(*args, expect=0):
    r = subprocess.run([PY, CLI] + list(args), cwd=B, capture_output=True,
                       text=True, encoding='utf-8', errors='ignore')
    assert r.returncode == expect, '%s rc=%d\n%s%s' % (args, r.returncode, r.stdout, r.stderr)
    return r.stdout


if os.path.isdir(D):
    shutil.rmtree(D)
run('init', '--dir', D, '--name', 'W2 合成夹具（非真实工程）',
    '--classification', 'synthetic_fixture')
os.makedirs(os.path.join(D, 'src'), exist_ok=True)
csv = os.path.join(D, 'src', 'boq.csv')
open(csv, 'w', encoding='utf-8').write(
    '编码,名称,单位,工程量,组价\n'
    '040101001001,人工平整场地,m2,300,A1-1:3.00\n'
    '010606008001,钢梯,t,2.13,A6-29:1|A6-157:1\n')
run('import-csv', '--dir', D, '--csv', csv)
# 合并要点（Chief 2026-11-16）：夹具必须同时有「汇总行」与「子目 REAL 基价」。
# set-composition 会把定额基价写进 boq_subitem.unit_price/price_grade —— 这正是 W3_impact 那半。
run('oplog', '--dir', D)                       # 建编辑 schema（currency: conversion_instance 列）
run('set-composition', '--dir', D, '--code', '040101001001', '--comps', 'A1-1:3.00')
run('set-composition', '--dir', D, '--code', '010606008001', '--comps', 'A6-29:1|A6-157:1')

# 插入两行汇总（合成值，刻意避开 20000/15000/2000 这些 PoC 常量）
con = sqlite3.connect(os.path.join(D, 'project.db'))
# import-csv 路径不建汇总表；按 cli._ensure_import_schema 的同一结构建（不另立 schema）
con.execute("""CREATE TABLE IF NOT EXISTS project_summary(
    id INTEGER PRIMARY KEY, label TEXT, amount NUMERIC, src TEXT)""")
con.execute("delete from project_summary")
con.executemany(
    "insert into project_summary(label,amount,src) values(?,?,?)",
    [('单价措施项目清单计价合计', 12345.67, 'synthetic_fixture'),
     ('单价措施人工费', 3456.78, 'synthetic_fixture'),
     ('其他项目清单计价合计', 23456.78, 'synthetic_fixture')])
con.commit()
con.close()
print('已插入合成汇总行：单价措施 12,345.67 ｜ 单价措施人工 3,456.78 ｜ 其他项目 23,456.78')

out = run('fee', '--dir', D, '--mode', 'quota', '--regime', '2013')
for line in out.splitlines():
    if any(k in line for k in ('其他项目费=', 'TOTAL_GATE', 'OK fee', 'FEE_RESULT', 'Σ')):
        print('  ' + line.strip())

con = sqlite3.connect(os.path.join(D, 'project.db'))
con.row_factory = sqlite3.Row
r = con.execute('select total,payload from fee_result order by id desc limit 1').fetchone()
p = json.loads(r['payload'])
con.close()
print('\n== 判据 ==')
checks = []


def chk(name, ok, detail=''):
    checks.append(ok)
    print('  %-40s %s %s' % (name, 'PASS' if ok else 'FAIL', detail))


chk('O 来源=有源', p['sources'].get('其他项目') == '有源', p['sources'])
chk('B 来源=有源', p['sources'].get('单价措施') == '有源', '')
chk('O 值=23456.78', abs(float(p['O']) - 23456.78) <= 0.01, p['O'])
chk('B 值=12345.67', abs(float(p['B']) - 12345.67) <= 0.01, p['B'])
chk('total 已出数（非 None）', r['total'] is not None, r['total'])
chk('Σ组成行 == total',
    abs(float(p['rows_sum']) - float(r['total'])) <= 0.01, '%s vs %s' % (p['rows_sum'], r['total']))
chk('口径判定=已判定', p['口径判定']['是否判定'] is True, p['口径判定']['性质'])
chk('O_行/B_行/B1_行 可回溯', bool(p['B_行'] and p['O_行'] and p.get('B1_行')),
    '%s / %s / %s' % (p['O_行'], p['B_行'], p.get('B1_行')))
chk('B1 有源且=B 内的人工', p['sources'].get('单价措施人工') == '有源'
    and abs(float(p.get('B1') or 0) - 3456.78) <= 0.01, p.get('B1'))

# 夹具合并判据：子目必须带 REAL 基价（否则换算与单价前后差都不可观测）
c2 = sqlite3.connect(os.path.join(D, 'project.db')); c2.row_factory = sqlite3.Row
_subs = list(c2.execute("select quota_code,price_grade,unit_price from boq_subitem order by id"))
c2.close()
chk('子目带 REAL 基价（夹具合并）',
    bool(_subs) and all(x['unit_price'] is not None for x in _subs)
    and any(x['price_grade'] == 'REAL' for x in _subs),
    [(x['quota_code'], x['price_grade'], x['unit_price']) for x in _subs])
print('\nW2_FIXTURE_RESULT=%s' % ('PASS' if all(checks) else 'FAIL'))
sys.exit(0 if all(checks) else 2)
