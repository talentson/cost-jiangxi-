# -*- coding: utf-8 -*-
import re
src = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
for i, l in enumerate(src, 1):
    if 'B1' in l or 'B_行' in l or 'O_行' in l:
        print('%4d %s' % (i, l.rstrip()[:130]))
