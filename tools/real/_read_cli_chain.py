# -*- coding: utf-8 -*-
src = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
for a, b, tag in ((340, 380, 'add-quota'), (380, 420, 'convert'), (700, 780, 'fee')):
    print('===== %s (%d-%d) =====' % (tag, a+1, b))
    for i in range(a, min(b, len(src))): print('%4d %s' % (i+1, src[i].rstrip()[:150]))
    print()
