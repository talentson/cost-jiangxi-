# -*- coding: utf-8 -*-
"""出场断言（修正本数口径）+ 重写批次标记 + 逐本桶值。只读产物、只写 out\reports 标记。
本数口径：只数 out\projects\real\<本目录>\out\表-05_*.json，排除 <本目录> 不是白改黑-* 的残留件。
"""
import os, glob, json, time, hashlib
B = r'D:\dsh\计价软件'
FORMAL = os.path.join(B, r'out\projects\real')
MARKER = os.path.join(B, r'out\reports\表05_批次标记.json')
T0, T1 = 1794636238, 1794636644          # 本次 run 窗口（guard 记录）
LO, HI = T0 - 5, T1 + 5

rows, stray = [], []
for f in glob.glob(os.path.join(FORMAL, '**', '表-05_*.json'), recursive=True):
    if '_变体' in f:
        continue
    book = os.path.basename(os.path.dirname(os.path.dirname(f)))
    st = os.stat(f)
    d = json.load(open(f, encoding='utf-8'))
    ps = d.get('分口径价差合计') or {}
    rec = {'本': book,
           'mtime': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(st.st_mtime)),
           'mtime_epoch': round(st.st_mtime, 3),
           'sha8': hashlib.sha256(open(f, 'rb').read()).hexdigest()[:8],
           'sha8_upper': hashlib.sha256(open(f, 'rb').read()).hexdigest()[:8].upper(),
           'CITY': ps.get('CITY_市本级'), 'PROVINCE': ps.get('PROVINCE_全省'),
           '可算': d.get('可算行数') or d.get('可算'),
           '文件': os.path.relpath(f, B)}
    if not book.startswith('白改黑-'):
        stray.append(rec); continue
    rec['窗口内'] = LO <= st.st_mtime <= HI
    rows.append(rec)
rows.sort(key=lambda r: r['mtime_epoch'])

print('== 13 本（按 mtime） ==')
print('%-8s %-14s %13s %12s %5s %9s %s' % ('mtime','本','CITY','PROVINCE','可算','sha8','窗口'))
for r in rows:
    print('%-8s %-14s %13s %12s %5s %9s %s' % (r['mtime'][11:], r['本'].replace('白改黑-',''),
          r['CITY'], r['PROVINCE'], r['可算'], r['sha8'], 'IN' if r['窗口内'] else 'OUT'))
outside = [r['本'] for r in rows if not r['窗口内']]
city = sum(float(r['CITY']) for r in rows if r['CITY'] not in (None, ''))
prov = sum(float(r['PROVINCE']) for r in rows if r['PROVINCE'] not in (None, ''))
ka = sum(int(r['可算']) for r in rows if r['可算'])
print('\n本数=%d 窗口外=%s 可算合计=%d CITY合计=%.2f PROVINCE合计=%.2f（%d 本有值）'
      % (len(rows), outside or '无', ka, city, prov, sum(1 for r in rows if r['PROVINCE'] not in (None,''))))
print('排除的残留件:', [(s['文件'], s['mtime']) for s in stray])
verdict = 'PASS' if (len(rows) == 13 and not outside) else 'FAIL'
print('出场断言 =', verdict)

# 重写批次标记（同一次运行窗口）
m = json.load(open(MARKER, encoding='utf-8')) if os.path.exists(MARKER) else {}
prev = m.get('批次状态')
m.update({'run_id': '20261114140358', 'start': T0, 'end': T1,
          'count': len(rows),
          '窗口': {'lo': LO, 'hi': HI, 'span_s': round(T1 - T0, 1)},
          'books': [{'本': r['本'], 'sha8': r['sha8'], 'mtime': r['mtime']} for r in rows],
          '出场断言': {'判据': '只数 out\\projects\\real\\白改黑-*\\out\\表-05_*.json；每本 mtime 落在本次窗口内且本数=13',
                       '本数': len(rows), '窗口外': outside, '排除残留件': [s['文件'] for s in stray],
                       '可算合计': ka, 'CITY合计': round(city, 2), 'PROVINCE合计': round(prov, 2),
                       '结论': verdict}})
if prev:
    prev['本批指纹'] = [{'本': r['本'], 'sha8': r['sha8'], 'mtime': r['mtime'],
                        'CITY': r['CITY'], 'PROVINCE': r['PROVINCE']} for r in rows]
    prev['可算合计'] = ka
    m['批次状态'] = prev
json.dump(m, open(MARKER, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('批次标记已重写 run_id=20261114140358 count=%d' % len(rows))
