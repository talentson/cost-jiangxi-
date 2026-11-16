# -*- coding: utf-8 -*-
import importlib.util, os
B = r'D:\dsh\计价软件'
def load(n, rel):
    sp = importlib.util.spec_from_file_location(n, os.path.join(B, rel))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
gx = load('gbq_xls', os.path.join('tools','import_','gbq_xls.py'))
p = os.path.join(B, r'out\gbq4_export\19#楼室外钢梯\19#楼室外钢梯\19#楼室外钢梯.xls')
rows, nr, nc = gx.to_rows(gx.read_xls(p))
print('行×列 = %d × %d' % (nr, nc))
for r in range(min(12, nr)):
    vals = ['%s=%r' % (chr(65+c) if c < 26 else 'C%d' % c, rows[r][c]) for c in range(nc) if str(rows[r][c]).strip()]
    print('r%-2d %s' % (r, ' | '.join(vals)[:300]))
