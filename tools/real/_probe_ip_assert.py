# -*- coding: utf-8 -*-
src = open(r'tools\engine\info_price.py', encoding='utf-8').read().splitlines()
print('总行数', len(src))
for i in range(120, 200):
    print('%4d %s' % (i+1, src[i].rstrip()[:165]))
