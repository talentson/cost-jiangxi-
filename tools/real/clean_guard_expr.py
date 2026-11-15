# -*- coding: utf-8 -*-
p = r'tools\real\run_t05_guarded.py'
s = open(p, encoding='utf-8').read()
s = s.replace("    _miss = MK.missing_keys(marker if 'marker' in dir() else MK.load())",
              "    _miss = MK.missing_keys(marker)")
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('cleaned AST OK')
lines = s.splitlines()
for i, l in enumerate(lines, 1):
    if 'MK.' in l or 'GUARD_MARKER_ASSERT' in l:
        print('%4d %s' % (i, l.rstrip()))
