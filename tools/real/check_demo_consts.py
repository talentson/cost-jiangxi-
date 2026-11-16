# -*- coding: utf-8 -*-
"""静态判据：演示常量只许出现在 calc_boq_poc.py（定义）、_bak_*、fix_*/real 修复脚本。"""
import os, re
ALLOW = ('calc_boq_poc.py',)
hits = []
for root, dirs, files in os.walk('.'):
    dirs[:] = [d for d in dirs if d not in ('_bak','__pycache__','.git','release')]
    for f in files:
        if not f.endswith('.py'): continue
        if f.startswith('_bak') or f.startswith('fix_') or f.startswith('_scan') or f.startswith('_show') or f.startswith('_probe'):
            continue
        p = os.path.join(root, f)
        try: src = open(p, encoding='utf-8', errors='ignore').read()
        except Exception: continue
        for i, l in enumerate(src.splitlines(), 1):
            if re.search(r'MEASURE_2013|OTHER_ITEMS', l):
                hits.append((p, i, l.strip()[:110]))
print('活代码里演示常量引用 %d 处：' % len(hits))
for p, i, l in hits: print('  %s:%d  %s' % (p, i, l))
