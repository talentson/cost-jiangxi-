# -*- coding: utf-8 -*-
src = open(r'tools\verify_after_decision.py', encoding='utf-8').read().splitlines()
for i in range(148, 186):
    print('%4d %s' % (i+1, src[i].rstrip()[:170]))
