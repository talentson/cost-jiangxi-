# -*- coding: utf-8 -*-
"""更新闭环测试：口径未定 → fee 按契约 exit 2、不出 total，但 A 与恒等式仍须成立。"""
p = r'tests\test_quota_closed_loop.py'
s = open(p, encoding='utf-8-sig').read()
s = s.replace('''    def run(*args):
        r = subprocess.run([PY, cli] + list(args), cwd=B, capture_output=True,
                           text=True, encoding='utf-8', errors='ignore')
        assert r.returncode == 0, '%s 失败：\\n%s%s' % (args, r.stdout, r.stderr)
        return r.stdout''',
'''    def run(*args, expect=0):
        r = subprocess.run([PY, cli] + list(args), cwd=B, capture_output=True,
                           text=True, encoding='utf-8', errors='ignore')
        assert r.returncode == expect, '%s rc=%d：\\n%s%s' % (args, r.returncode, r.stdout, r.stderr)
        return r.stdout''', 1)
s = s.replace("    out = run('fee', '--dir', d, '--mode', 'quota')",
              "    out = run('fee', '--dir', d, '--mode', 'quota', expect=2)\n"
              "    assert 'FEE_RESULT=TOTAL_UNVERIFIED' in out, out\n"
              "    assert '口径待核实' in out, out", 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('测试已按新契约更新')
