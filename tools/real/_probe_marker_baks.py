# -*- coding: utf-8 -*-
import json, glob, os, shutil, time
print('== 备份清单（新→旧）==')
baks = sorted(glob.glob(r'out\reports\_bak\表05_批次标记_*.json'), key=os.path.getmtime, reverse=True)
for p in baks[:8]:
    m = json.load(open(p, encoding='utf-8')); st = m.get('批次状态') or {}
    print('%-58s run=%s books=%s 键=%d 有expected=%s 有判据=%s'
          % (os.path.basename(p), m.get('run_id'), m.get('count'), len(st),
             'expected_after_unfreeze' in st, '判据' in st))
print('\n== 当前正本 ==')
m = json.load(open(r'out\reports\表05_批次标记.json', encoding='utf-8'))
print('run_id=%s books=%s' % (m.get('run_id'), m.get('count')))
