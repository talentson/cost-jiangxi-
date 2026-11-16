# -*- coding: utf-8 -*-
import os, re
pats = [('140092.10', re.compile(r'140[.,]?092[.,]10|140092\.1\b')),
        ('140054.42', re.compile(r'140[.,]?054[.,]42|140054\.42')),
        ('62399.63', re.compile(r'62[.,]?399[.,]63|62399\.63'))]
hits = {k: [] for k, _ in pats}
skip_dirs = {'_bak', '__pycache__'}
for root, dirs, files in os.walk('.'):
    dirs[:] = [d for d in dirs if d not in skip_dirs and not d.startswith('.git')]
    for f in files:
        if not f.lower().endswith(('.json', '.md', '.csv', '.txt', '.html', '.js')):
            continue
        p = os.path.join(root, f)
        try:
            if os.path.getsize(p) > 6_000_000: continue
            txt = open(p, encoding='utf-8', errors='ignore').read()
        except Exception:
            continue
        for k, rx in pats:
            if rx.search(txt): hits[k].append(p)
for k, v in hits.items():
    print('%s 残留 %d 个文件' % (k, len(v)))
    for p in v[:12]: print('   ', p)
