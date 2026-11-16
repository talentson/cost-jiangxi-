# -*- coding: utf-8 -*-
src = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
for i in range(930, 1000): print('%4d %s' % (i+1, src[i].rstrip()[:150]))
