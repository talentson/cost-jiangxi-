# -*- coding: utf-8 -*-
"""compute_fee 返回 total 时不要把 None 字符串化（'None' 会一路写进库与 payload）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''            "rows": [list(r) for r in res["rows"]], "total": str(res["total"]),'''
new = '''            "rows": [list(r) for r in res["rows"]],
            "total": (str(res["total"]) if res["total"] is not None else None),'''
assert old in s, '未匹配'
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('compute_fee total 不再字符串化 None')
