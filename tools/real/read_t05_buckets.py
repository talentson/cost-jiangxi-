# -*- coding: utf-8 -*-
"""读 13 本表-05 json：逐本 分口径 PROVINCE/CITY、可算行、mtime、sha8。只读。"""
import os, glob, json, time, hashlib
root = r'out\projects\real'
tot_all = 0.0; prov_tot = 0.0
rows = []
for f in glob.glob(os.path.join(root, '**', '表-05_*.json'), recursive=True):
    if '_变体' in f: continue
    st = os.stat(f)
    d = json.load(open(f, encoding='utf-8'))
    bk = os.path.basename(os.path.dirname(os.path.dirname(f)))
    ps = d.get('分口径价差合计') or d.get('分口径合计') or {}
    city = ps.get('CITY_市本级')
    prov = ps.get('PROVINCE_全省')
    ka = d.get('可算行数') or d.get('可算') 
    rows.append((time.strftime('%H:%M:%S', time.localtime(st.st_mtime)), bk, city, prov, d.get('价差合计'), ka, hashlib.sha256(open(f,'rb').read()).hexdigest()[:8]))
rows.sort()
print('%-9s %-14s %14s %12s %12s %6s %8s' % ('mtime','本','CITY','PROVINCE','top价差合计','可算','sha8'))
for r in rows:
    print('%-9s %-14s %14s %12s %12s %6s %8s' % r)
"ty" if False else None
citysum = sum(float(r[2]) for r in rows if r[2] not in (None,''))
provsum = sum(float(r[3]) for r in rows if r[3] not in (None,''))
print('\nCITY 合计 = %.2f （%d 本有值）' % (citysum, sum(1 for r in rows if r[2] not in (None,''))))
print('PROVINCE 合计 = %.2f （%d 本有值）' % (provsum, sum(1 for r in rows if r[3] not in (None,''))))
