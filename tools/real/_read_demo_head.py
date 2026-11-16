# -*- coding: utf-8 -*-
src = open(r'tools\demo_run.py', encoding='utf-8').read().splitlines()
for i in range(0, 60): print('%4d %s' % (i+1, src[i].rstrip()[:150]))
