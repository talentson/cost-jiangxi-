# -*- coding: utf-8 -*-
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''    p = sub.add_parser("init"); p.add_argument("--dir", required=True)'''
new = '''    p = sub.add_parser("init"); p.add_argument("--dir", required=True)
    p.add_argument("--classification", default="",
                   help="登记口径判定第 3 级证据（如 sjms-04/06、JiangXi2004）；不填=未登记")'''
assert old in s and '--classification' not in s.split('def cmd_init')[0]
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('init 解析器已加 --classification')
