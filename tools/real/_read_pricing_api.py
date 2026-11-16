# -*- coding: utf-8 -*-
import re
for p in (r'tools\engine\pricing_v2.py', r'tools\engine\pricing.py', r'tools\engine\fee_registry.py'):
    try: src = open(p, encoding='utf-8').read().splitlines()
    except Exception as e: print(p, '读取失败', e); continue
    print('===== %s （%d 行）=====' % (p, len(src)))
    print('  ' + '\n  '.join(src[i].rstrip()[:130] for i in range(min(12, len(src)))))
    print('  -- 公开函数 --')
    for i, l in enumerate(src, 1):
        if re.match(r'^def [a-zA-Z]', l): print('  %4d %s' % (i, l.rstrip()[:120]))
    print()
