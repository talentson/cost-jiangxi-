# -*- coding: utf-8 -*-
"""给守卫加标记路径覆盖（测试用），避免验证时写到正式标记。"""
p = r'tools\real\run_t05_guarded.py'
s = open(p, encoding='utf-8').read()
s = s.replace("MARKER = os.path.join(B, r'out\\reports\\表05_批次标记.json')",
              "MARKER = os.environ.get('JXJIA_T05_MARKER') or os.path.join(B, r'out\\reports\\表05_批次标记.json')")
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('MARKER override:', "JXJIA_T05_MARKER" in s)
