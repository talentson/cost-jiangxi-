# -*- coding: utf-8 -*-
src = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
for i in range(1423, 1432): print('%4d %s' % (i+1, src[i].rstrip()[:160]))
print('--- 真实件 ---')
import glob
for f in glob.glob(r'out\gbq4_export\**\*.xls', recursive=True):
    import os; print('  %8d  %s' % (os.path.getsize(f), f))
