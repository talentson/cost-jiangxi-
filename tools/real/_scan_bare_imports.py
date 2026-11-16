# -*- coding: utf-8 -*-
import os
print('== 裸导入扫描（from/import sqopen 或 tools.lib 模块）==')
for root, dirs, files in os.walk('.'):
    dirs[:] = [d for d in dirs if d not in ('_bak','__pycache__','.git')]
    for f in files:
        if not f.endswith('.py'): continue
        p = os.path.join(root, f)
        try: src = open(p, encoding='utf-8', errors='ignore').read()
        except Exception: continue
        for i, l in enumerate(src.splitlines(), 1):
            t = l.strip()
            if t.startswith('from sqopen') or t.startswith('import sqopen'):
                print('  裸导入 %s:%d  %s' % (p, i, t))
            elif 'tools.lib' in t:
                print('  包导入 %s:%d  %s' % (p, i, t))
