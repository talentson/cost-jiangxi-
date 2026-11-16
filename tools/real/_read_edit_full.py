# -*- coding: utf-8 -*-
src = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
for a,b in ((1399,1406),(1505,1545),(1555,1600)):
    print('===== %d-%d =====' % (a,b))
    for i in range(a-1, min(b, len(src))): print('%4d %s' % (i+1, src[i].rstrip()[:145]))
    print()
