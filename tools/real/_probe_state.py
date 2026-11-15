# -*- coding: utf-8 -*-
src = open(r'tools\reports\gen_material_diff.py', encoding='utf-8').read().splitlines()
print('== 220-236 ==')
for i in range(219, 236):
    print('%4d %s' % (i+1, src[i].rstrip()[:175]))
print('\n== 关键符号 ==')
keys = ['VARIETY_HOLD_NOTE', 'SCOPE_BLOCK_STATUS', '--tag', '148821', '单位不符', 'VARIETY_PENDING']
for i, l in enumerate(src, 1):
    for k in keys:
        if k in l:
            print('%4d [%s] %s' % (i, k, l.rstrip()[:150]))
            break
