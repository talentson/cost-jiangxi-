# -*- coding: utf-8 -*-
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
s = s.replace('''               "单价措施人工额": D(0)}''', '''               "单价措施人工额": "0"}''', 1)
s = s.replace('''                (regime, json.dumps(payload, ensure_ascii=False),''',
              '''                (regime, json.dumps(payload, ensure_ascii=False, default=str),''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('sources 去 Decimal + dumps default=str')
