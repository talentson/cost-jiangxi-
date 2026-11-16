# -*- coding: utf-8 -*-
"""③ 夹具合并：W2_合成夹具 补上 REAL 基价（用 set-composition 落 unit_price），
   使其同时具备「汇总行三行」与「子目带基价」两半，成为唯一夹具。"""
p = r'tools\real\make_w2_fixture.py'
s = open(p, encoding='utf-8-sig').read()
if 'set-composition' not in s:
    s = s.replace('''run('import-csv', '--dir', D, '--csv', csv)''',
'''run('import-csv', '--dir', D, '--csv', csv)
# 合并要点（Chief 2026-11-16）：夹具必须同时有「汇总行」与「子目 REAL 基价」。
# set-composition 会把定额基价写进 boq_subitem.unit_price/price_grade —— 这正是 W3_impact 那半。
run('oplog', '--dir', D)                       # 建编辑 schema（currency: conversion_instance 列）
run('set-composition', '--dir', D, '--code', '040101001001', '--comps', 'A1-1:3.00')
run('set-composition', '--dir', D, '--code', '010606008001', '--comps', 'A6-29:1|A6-157:1')''', 1)
    s = s.replace('''chk('B1 有源且=B 内的人工', p['sources'].get('单价措施人工') == '有源'
    and abs(float(p.get('B1') or 0) - 3456.78) <= 0.01, p.get('B1'))''',
'''chk('B1 有源且=B 内的人工', p['sources'].get('单价措施人工') == '有源'
    and abs(float(p.get('B1') or 0) - 3456.78) <= 0.01, p.get('B1'))

# 夹具合并判据：子目必须带 REAL 基价（否则换算与单价前后差都不可观测）
c2 = sqlite3.connect(os.path.join(D, 'project.db')); c2.row_factory = sqlite3.Row
_subs = list(c2.execute("select quota_code,price_grade,unit_price from boq_subitem order by id"))
c2.close()
chk('子目带 REAL 基价（夹具合并）',
    bool(_subs) and all(x['unit_price'] is not None for x in _subs)
    and any(x['price_grade'] == 'REAL' for x in _subs),
    [(x['quota_code'], x['price_grade'], x['unit_price']) for x in _subs])''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('夹具脚本已合并 REAL 基价部分')
