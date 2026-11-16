# -*- coding: utf-8 -*-
import re
src = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
idx = [i for i, l in enumerate(src) if l.startswith('def cmd_convert')]
print('cmd_convert 起始行:', [i+1 for i in idx])
for i in range(idx[0], min(idx[0]+55, len(src))): print('%4d %s' % (i+1, src[i].rstrip()[:150]))
print('\n== convert/compute_fee 的来源模块 ==')
for i, l in enumerate(src, 1):
    if 'compute_fee' in l and ('import' in l or 'def ' in l): print('%4d %s' % (i, l.rstrip()[:140]))
    if re.match(r'^(import|from) ', l) and ('calc' in l or 'pricing' in l or 'fee' in l): print('%4d %s' % (i, l.rstrip()[:140]))
