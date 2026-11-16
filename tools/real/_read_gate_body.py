# -*- coding: utf-8 -*-
src = open(r'tools\qa\total_gate.py', encoding='utf-8').read().splitlines()
for i in range(56, 133): print('%4d %s' % (i+1, src[i].rstrip()[:150]))
