# -*- coding: utf-8 -*-
"""demo_run：缺源态下 report 按契约拒出，报表数应为 0，不是 4。"""
p = r'tools\demo_run.py'
s = open(p, encoding='utf-8-sig').read()
s = s.replace('''        ("报表数=4", reports == 4),''',
              '''        ("报表缺源拒出（0 份）", reports == 0 and "缺源即拒出" in outr),''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('demo_run 报表判据已按缺源态更新')
