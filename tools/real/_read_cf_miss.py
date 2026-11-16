# -*- coding: utf-8 -*-
src = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
i0 = next(i for i,l in enumerate(src) if 'def compute_fee' in l)
for i in range(i0, i0+70): print('%4d %s' % (i+1, src[i].rstrip()[:150]))
