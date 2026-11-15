# -*- coding: utf-8 -*-
"""统计 out\projects\real 下 表-05_*.json 的 mtime 分布与本数（只读）。"""
import os, glob, time, json
root = r'out\projects\real'
files = glob.glob(os.path.join(root, '**', '表-05_*.json'), recursive=True)
rows = []
for f in files:
    st = os.stat(f)
    rows.append((time.strftime('%H:%M:%S', time.localtime(st.st_mtime)), st.st_size, os.path.basename(os.path.dirname(os.path.dirname(f))), f))
rows.sort()
print('本数 =', len(rows))
for m, sz, bk, f in rows:
    print('  %s  %8d  %s' % (m, sz, bk))
print('\n最新 mtime =', rows[-1][0] if rows else '-')
# 残留进程探测
import subprocess
out = subprocess.run(['wmic', 'process', 'where', "name='python.exe'", 'get', 'processid,commandline'], capture_output=True, text=True, errors='ignore').stdout
hit = [l.strip() for l in out.splitlines() if 'gen_material_diff' in l]
print('\n仍在跑的 gen_material_diff 进程数 =', len(hit))
for h in hit: print('  ', h[:180])
