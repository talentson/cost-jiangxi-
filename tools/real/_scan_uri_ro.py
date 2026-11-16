# -*- coding: utf-8 -*-
import os, re
hits = []
for root, dirs, files in os.walk('tools'):
    if '_bak' in root: continue
    for f in files:
        if not f.endswith('.py'): continue
        p = os.path.join(root, f)
        try: src = open(p, encoding='utf-8').read()
        except Exception: continue
        for i, l in enumerate(src.splitlines(), 1):
            if 'mode=ro' in l:
                hits.append((p, i, l.strip()[:110]))
print('使用 ?mode=ro 的位置 %d 处：' % len(hits))
for h in hits: print('  %s:%d  %s' % h)
