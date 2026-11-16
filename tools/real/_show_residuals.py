# -*- coding: utf-8 -*-
for p in (r'tools\interface\p5_gen_v35.py', r'tools\interface\p5_gen_from_engine.py'):
    print('==', p)
    for i, l in enumerate(open(p, encoding='utf-8-sig').read().splitlines(), 1):
        if 'MEASURE_2013' in l or 'OTHER_ITEMS' in l:
            print('%4d %s' % (i, l.rstrip()[:150]))
