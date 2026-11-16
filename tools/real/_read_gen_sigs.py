# -*- coding: utf-8 -*-
import re
for p in (r'tools\interface\p5_gen_v35.py', r'tools\interface\p5_gen_from_engine.py', r'tools\interface\p5_from_project.py'):
    src = open(p, encoding='utf-8').read().splitlines()
    print('===== %s (%d 行) =====' % (p, len(src)))
    for i,l in enumerate(src,1):
        if re.match(r'^def ', l) or 'p5_gen' in l or 'build(' in l or 'db' in l.lower() and 'path' in l.lower():
            print('%4d %s' % (i, l.rstrip()[:140]))
    print()
