# -*- coding: utf-8 -*-
src = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
for a,b in ((1328,1412),(1540,1570),(1605,1625)):
    print('===== %d-%d =====' % (a,b))
    for i in range(a-1, min(b, len(src))): print('%4d %s' % (i+1, src[i].rstrip()[:140]))
    print()
