# -*- coding: utf-8 -*-
"""隔离分项恒等式测试（先红后绿）。
断言要点：
 A 分项须含 city_unknown / non_material（旧代码只看 5 项，漏 98 与 22）
 B 字段缺失时不得静默通过：须给出 UNVERIFIED 标记（旧代码 all(...) 一假就整段跳过）
 C 真不等必须 raise（不能被“缺字段”掩盖）
 D strict=True 时缺字段也 raise
"""
import json, os, sys, tempfile

B = r'D:\dsh\计价软件'
sys.path.insert(0, os.path.join(B, 'tools', 'engine'))
import info_price as ip

TMP = os.path.join(B, r'out\_变体\_隔离恒等式测试', '城市列位校验.json')
os.makedirs(os.path.dirname(TMP), exist_ok=True)


def write_case(entry):
    json.dump({'periods': {'2021-06': entry}}, open(TMP, 'w', encoding='utf-8'), ensure_ascii=False)
    ip.CITY_RELIABILITY_JSON = TMP


def base(**kw):
    e = {'rows': 6588, 'quarantined_rows': 655, 'hard_error_rows': 245,
         'unit_missing_rows': 271, 'unit_wrong_rows': 37, 'seq_shift_rows': 4,
         'city_unknown_rows': 98}
    e.update(kw)
    return e

fails = []


def chk(name, cond, detail=''):
    print('  %-46s %s %s' % (name, 'PASS' if cond else 'FAIL', detail))
    if not cond:
        fails.append(name)


print('== A 旧件（含 city_unknown、无 no_reason/non_material）==')
write_case(base())
q = ip.city_quarantine('2021-06')
ident = q.get('identity') or {}
chk('A1 分项和 = 655（含 city_unknown 98）', ident.get('sum') == 655, str(ident.get('sum')))
chk('A2 与 quarantined_rows 相符', ident.get('diff') == 0, str(ident.get('diff')))
chk('A3 缺字段时状态为 UNVERIFIED（不静默）', ident.get('status') == 'UNVERIFIED', str(ident.get('status')))
chk('A4 缺字段名单非空且可读', bool(ident.get('missing')), str(ident.get('missing')))

print('== B 新 CSV 口径（679 = 245+271+37+6+98+22）==')
write_case(base(quarantined_rows=679, seq_shift_rows=6, non_material_rows=22, no_reason_rows=0))
q = ip.city_quarantine('2021-06')
ident = q.get('identity') or {}
chk('B1 六项和 = 679', ident.get('sum') == 679, str(ident.get('sum')))
chk('B2 状态 PASS', ident.get('status') == 'PASS', str(ident.get('status')))

print('== C 真不等必须 raise ==')
write_case(base(quarantined_rows=679, seq_shift_rows=6, non_material_rows=0, no_reason_rows=0))
try:
    ip.city_quarantine('2021-06')
    chk('C1 657≠679 应 raise', False, '没有 raise')
except ValueError as e:
    chk('C1 657≠679 应 raise', True, str(e)[:60])

print('== D strict=True 缺字段也 raise ==')
write_case(base())
try:
    ip.city_quarantine('2021-06', strict=True)
    chk('D1 strict 缺字段应 raise', False, '没有 raise')
except ValueError as e:
    chk('D1 strict 缺字段应 raise', True, str(e)[:60])

print('\n隔离恒等式测试 =', 'PASS' if not fails else 'FAIL（%d 项）' % len(fails))
sys.exit(0 if not fails else 1)
