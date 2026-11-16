# -*- coding: utf-8 -*-
src = open(r'tools\real\verify_sjms_loop.py', encoding='utf-8').read().splitlines()
for i in range(26, 40): print('%4d %s' % (i+1, src[i].rstrip()[:150]))
