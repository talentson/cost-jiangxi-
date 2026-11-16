# -*- coding: utf-8 -*-
import os
for root, dirs, files in os.walk('tools'):
    if '_bak' in root: continue
    for f in files:
        if not f.endswith('.py'): continue
        p = os.path.join(root, f)
        try: src = open(p, encoding='utf-8').read()
        except Exception: continue
        for kw in ('OTHER_ITEMS', 'MEASURE_2013'):
            if kw in src:
                for i, l in enumerate(src.splitlines(), 1):
                    if kw in l: print('%-44s %4d %s' % (p, i, l.strip()[:110]))
