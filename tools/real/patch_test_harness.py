# -*- coding: utf-8 -*-
p = r'tools\real\test_guard_rollback.py'
s = open(p, encoding='utf-8').read()
s = s.replace("ROOT = os.path.join(B, r'out\\_变体\\_回滚验证')",
              "ROOT = os.path.join(B, r'out\\_变体\\_回滚验证')\nFAKEDIR = os.path.join(B, r'out\\_变体\\_假生成器')")
s = s.replace("    p = os.path.join(ROOT, 'fake_gen_%d.py' % touch_n)",
              "    os.makedirs(FAKEDIR, exist_ok=True)\n    p = os.path.join(FAKEDIR, 'fake_gen_%d.py' % touch_n)")
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('TEST HARNESS OK')
