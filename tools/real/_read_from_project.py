# -*- coding: utf-8 -*-
src = open(r'tools\interface\p5_from_project.py', encoding='utf-8').read().splitlines()
for i in range(484, 560): print('%4d %s' % (i+1, src[i].rstrip()[:150]))
