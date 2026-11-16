# -*- coding: utf-8 -*-
import re, os
p = r'tools\engine\calc_boq_poc.py'
src = open(p, encoding='utf-8').read().splitlines()
print('== calc_boq_poc.py %d 行；定额价来源 ==' % len(src))
for i, l in enumerate(src, 1):
    if re.search(r'(sqlite|\.db|QUOTA|apply_conversions|def )', l) and not l.strip().startswith('#'):
        print('%4d %s' % (i, l.rstrip()[:140]))
print('\n== 可用库 ==')
for f in (r'out\gld.sqlite', r'out\sjms_quota.sqlite', r'out\信息价\info_price.sqlite'):
    print('  %-34s %s' % (f, '存在 %d MB' % (os.path.getsize(f)//1048576) if os.path.exists(f) else '不存在'))
