# -*- coding: utf-8 -*-
p = r'tools\real\run_t05_guarded.py'
s = open(p, encoding='utf-8-sig').read()
s = s.replace("GEN = os.path.join(B, r'tools\\reports\\gen_material_diff.py')",
              "GEN = os.environ.get('JXJIA_T05_GEN') or os.path.join(B, r'tools\\reports\\gen_material_diff.py')")
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('GEN env override:', 'JXJIA_T05_GEN' in s)

# 测试脚本：跑守卫时把 GEN 指到假生成器
q = r'tools\real\test_guard_rollback.py'
t = open(q, encoding='utf-8-sig').read()
if 'JXJIA_T05_GEN' not in t:
    t = t.replace("    env['JXJIA_T05_MARKER'] = MARKER",
                  "    env['JXJIA_T05_MARKER'] = MARKER\n    env['JXJIA_T05_GEN'] = gen")
    t = t.replace("    cmd = [PY, GUARD] + mode + ['--', gen]",
                  "    cmd = [PY, GUARD] + mode + ['--', '--stub']")
open(q, 'w', encoding='utf-8', newline='\n').write(t)
import ast; ast.parse(t); print('harness GEN env:', 'JXJIA_T05_GEN' in t)
