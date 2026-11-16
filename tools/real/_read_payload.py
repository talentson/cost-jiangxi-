# -*- coding: utf-8 -*-
src = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
import re
idx = [i for i,l in enumerate(src) if 'payload = {' in l]
print('payload 定义行:', [i+1 for i in idx])
i0 = idx[-1]
for i in range(i0, min(i0+18, len(src))): print('%4d %s' % (i+1, src[i].rstrip()[:150]))
