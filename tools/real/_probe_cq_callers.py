# -*- coding: utf-8 -*-
import os, re
hits = []
for root, dirs, files in os.walk('tools'):
    if '_bak' in root: continue
    for f in files:
        if not f.endswith('.py'): continue
        p = os.path.join(root, f)
        try: lines = open(p, encoding='utf-8').read().splitlines()
        except Exception: continue
        for i, l in enumerate(lines, 1):
            if 'city_quarantine' in l:
                hits.append((p, i, l.strip()[:120]))
print('city_quarantine 引用点 %d 处：' % len(hits))
for h in hits: print('  %s:%d  %s' % h)
