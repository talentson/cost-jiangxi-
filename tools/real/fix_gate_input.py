# -*- coding: utf-8 -*-
"""门禁输入补「下浮前总造价=rows_sum」：口径未定不出 total 时，C1 仍能以 rows_sum 为基准复算。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''    gate = _load_total_gate().check({
        "rows": gate_rows,
        "total": str(r["total"]) if judged else None,'''
new = '''    gate = _load_total_gate().check({
        "rows": gate_rows,
        "下浮前总造价": r["rows_sum"],
        "total": str(r["total"]) if judged else None,'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('门禁输入已补 rows_sum')
