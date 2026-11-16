# -*- coding: utf-8 -*-
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''               "B_行": r.get("B_行"), "O_行": r.get("O_行"),'''
new = '''               "B_行": r.get("B_行"), "O_行": r.get("O_行"),
               "B1": r.get("B1"), "B1_行": r.get("B1_行"),'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('payload 补 B1 / B1_行')
