# -*- coding: utf-8 -*-
import re
src = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
i0 = next(i for i,l in enumerate(src) if l.startswith('def compute_fee'))
i1 = next(i for i,l in enumerate(src) if l.startswith('def compute_direct'))
print('compute_fee %d-%d' % (i0+1, i1))
for i in range(i0, i1):
    if 'str(' in src[i]:
        print('%4d %s' % (i+1, src[i].rstrip()[:150]))
