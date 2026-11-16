# -*- coding: utf-8 -*-
"""payload 补 total 同值键（与 fee_result.total 一致），避免读 payload 的人漏掉总造价。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''               "rows_sum": r["rows_sum"], "status": r["status"],'''
new = '''               "rows_sum": r["rows_sum"], "total": (str(r["total"]) if r["total"] is not None else None),
               "status": r["status"],'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('payload 补 total 键')
