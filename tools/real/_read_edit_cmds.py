# -*- coding: utf-8 -*-
import re
src = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
for name in ('def cmd_set_composition', 'def cmd_apply_conv', 'def cmd_revoke'):
    i0 = next(i for i,l in enumerate(src) if l.startswith(name))
    print('===== %s (%d) =====' % (name, i0+1))
    for i in range(i0, min(i0+40, len(src))):
        l = src[i]
        if l.strip().startswith('def ') and i > i0: break
        if 'print(' in l or 'return' in l or 'operation_log' in l or 'insert' in l:
            print('%4d %s' % (i+1, l.rstrip()[:150]))
    print()
