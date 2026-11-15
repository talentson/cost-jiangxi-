# -*- coding: utf-8 -*-
p = r'tools\verify_after_decision.py'
src = open(p, encoding='utf-8').read().splitlines()
print('总行数 =', len(src))
print('== 前 30 行 ==')
for i, l in enumerate(src[:30], 1): print('%4d %s' % (i, l.rstrip()[:150]))
print('\n== 读 _gate 五档相关行 ==')
for i, l in enumerate(src, 1):
    if '未覆盖五档' in l or '_gate' in l or 'five' in l.lower() or '五档' in l:
        print('%4d %s' % (i, l.rstrip()[:160]))
