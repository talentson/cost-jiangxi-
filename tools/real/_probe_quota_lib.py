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
        if 'sjms_quota' in src:
            n = src.count('sjms_quota')
            hits.append((n, p))
print('引用 sjms_quota 的文件：')
for n, p in sorted(hits, reverse=True)[:12]: print('  %-52s %d 次' % (p, n))
print('\n== calc_boq_poc QUOTA 前 6 条 ==')
import importlib.util
B = r'D:\dsh\计价软件'
sp = importlib.util.spec_from_file_location('cp', os.path.join(B, 'tools','engine','calc_boq_poc.py'))
m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
for i, (k, v) in enumerate(m.QUOTA.items()):
    if i >= 6: break
    print('  %-16s %s %s' % (k, v[0], v[1]))
print('  QUOTA 共 %d 个定额码' % len(m.QUOTA))
