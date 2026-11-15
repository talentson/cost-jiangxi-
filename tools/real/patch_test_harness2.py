# -*- coding: utf-8 -*-
import io
p = r'tools\real\test_guard_rollback.py'
s = open(p, encoding='utf-8-sig').read()
if 'FAKEDIR' not in s:
    s = s.replace("ROOT = os.path.join(B, r'out\\_变体\\_回滚验证')",
                  "ROOT = os.path.join(B, r'out\\_变体\\_回滚验证')\nFAKEDIR = os.path.join(B, r'out\\_变体\\_假生成器')")
    s = s.replace("    p = os.path.join(ROOT, 'fake_gen_%d.py' % touch_n)",
                  "    os.makedirs(FAKEDIR, exist_ok=True)\n    p = os.path.join(FAKEDIR, 'fake_gen_%d.py' % touch_n)")
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('HARNESS OK ｜ FAKEDIR:', 'FAKEDIR' in s, '｜ 生成器落点:', "os.path.join(FAKEDIR" in s)
