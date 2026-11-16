# -*- coding: utf-8 -*-
import re
p = r'tools\import_\gbq_xls.py'
src = open(p, encoding='utf-8').read().splitlines()
print('== gbq_xls.py 共 %d 行；公开 API ==' % len(src))
for i, l in enumerate(src, 1):
    if re.match(r'^(def |class |[A-Z_]{3,} =)', l): print('%4d %s' % (i, l.rstrip()[:150]))
print('\n== 末尾 20 行 ==')
for i in range(max(0, len(src)-20), len(src)): print('%4d %s' % (i+1, src[i].rstrip()[:150]))
