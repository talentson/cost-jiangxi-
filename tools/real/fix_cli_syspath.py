# -*- coding: utf-8 -*-
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''    gx = _load("gbq_xls", os.path.join("tools", "import_", "gbq_xls.py"))'''
new = '''    if WS not in sys.path:          # gccp_xlsx 用 `from tools.model.project import ...`
        sys.path.insert(0, WS)
    gx = _load("gbq_xls", os.path.join("tools", "import_", "gbq_xls.py"))'''
assert old in s and 'if WS not in sys.path' not in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('已加 WS 到 sys.path')
