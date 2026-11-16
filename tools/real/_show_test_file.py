# -*- coding: utf-8 -*-
src = open(r'tests\test_fee_no_fabricated.py', encoding='utf-8').read().splitlines()
for i, l in enumerate(src[24:40], 25): print('%4d %s' % (i, l.rstrip()[:140]))
print('--- B1 出现次数:', sum('B1' in l for l in src))
