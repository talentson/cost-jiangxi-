# -*- coding: utf-8 -*-
import glob, os
dirs = sorted(glob.glob(r'out\demo_run_2026*'))
print('历史运行目录 %d 个：' % len(dirs))
for d in dirs[:6]: print('  ', d)
print('  ...' if len(dirs) > 6 else '')
