# -*- coding: utf-8 -*-
import re
p = r'tools\reports\gen_material_diff.py'
src = open(p, encoding='utf-8').read().splitlines()
print('== SCOPE_BLOCK_IDS 定义区 ==')
for i,l in enumerate(src,1):
    if 'SCOPE_BLOCK_IDS' in l:
        print('%4d %s' % (i, l.rstrip()[:170]))
print()
print('== bp 赋值处 ==')
for i,l in enumerate(src,1):
    if re.search(r'\bbp\s*=', l) or 'bp =' in l:
        print('%4d %s' % (i, l.rstrip()[:170]))
print()
print('== 148821 / 石屑 出现处 ==')
for i,l in enumerate(src,1):
    if '148821' in l or '石屑' in l:
        print('%4d %s' % (i, l.rstrip()[:170]))
