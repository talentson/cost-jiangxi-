# -*- coding: utf-8 -*-
import re
p = r'tools\qa\total_gate.py'
if __import__('os').path.exists(p):
    src = open(p, encoding='utf-8').read().splitlines()
    print('== total_gate.py %d 行 ==' % len(src))
    for i, l in enumerate(src, 1):
        if re.match(r'^(def |[A-Z_]{3,} =)', l) or 'return' in l[:20]: print('%4d %s' % (i, l.rstrip()[:140]))
    print('\n== 全文前 40 行 ==')
    for i in range(min(40, len(src))): print('%4d %s' % (i+1, src[i].rstrip()[:140]))
else:
    print('total_gate.py 不存在')
print('\n== cli cmd_import（csv）==')
c = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
for i in range(148, 180): print('%4d %s' % (i+1, c[i].rstrip()[:140]))
