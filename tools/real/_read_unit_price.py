# -*- coding: utf-8 -*-
src = open(r'tools\engine\calc_boq_poc.py', encoding='utf-8').read().splitlines()
for i in range(205, 330):
    print('%4d %s' % (i+1, src[i].rstrip()[:150]))
