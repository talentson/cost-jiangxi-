# -*- coding: utf-8 -*-
"""set-composition 在 import-csv 工程上缺 ref_price 列 → 先补 schema（该列只增不删，幂等）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''def cmd_set_composition(a):
    con = _db(a.dir)
    _ensure_edit_schema(con)'''
new = '''def cmd_set_composition(a):
    con = _db(a.dir)
    _ensure_edit_schema(con)
    _ensure_import_schema(con)      # import-csv 工程没有 ref_price 列；该补列只增不删、幂等'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('set-composition 补 schema')
