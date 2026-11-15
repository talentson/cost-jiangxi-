# -*- coding: utf-8 -*-
"""补：可算行数键名、逐本取整差、写入双向对账与取整判据。只写 out\reports 标记。"""
import os, glob, json
B = r'D:\dsh\计价软件'
FORMAL = os.path.join(B, r'out\projects\real')
MARKER = os.path.join(B, r'out\reports\表05_批次标记.json')

# 键名探测
f0 = glob.glob(os.path.join(FORMAL, r'白改黑-丰源路\out\表-05_*.json'))[0]
d0 = json.load(open(f0, encoding='utf-8'))
cand = [k for k in d0 if '可算' in k or 'count' in k.lower()]
print('可算相关键:', {k: d0[k] for k in cand})

# 全精度参考（独立复算，第二意见）
FULL = {'白改黑-丰源路': 87453.38, '白改黑-兴园路': 239211.07, '白改黑-创元路': 46912.79,
        '白改黑-合盛路': 125754.38, '白改黑-梧桐大道附属': 4185.54, '白改黑-正佳路': 133402.78,
        '白改黑-滨江西路': 84329.41, '白改黑-瓷苑路': 76801.64, '白改黑-长城创域路': 106048.12,
        '白改黑-长虹路': 35995.96, '白改黑-龙井路': 0.0}

rows, ka = [], 0
for f in glob.glob(os.path.join(FORMAL, '**', '表-05_*.json'), recursive=True):
    if '_变体' in f: continue
    book = os.path.basename(os.path.dirname(os.path.dirname(f)))
    if not book.startswith('白改黑-'): continue
    d = json.load(open(f, encoding='utf-8'))
    ps = d.get('分口径价差合计') or {}
    cnt = None
    for k in ('可算行数', '可算行数_本表', '可算数'):
        if k in d: cnt = d[k]; break
    if cnt is None:
        cnt = sum(1 for x in (d.get('行') or []) if str(x.get('status') or '').startswith('可算'))
    ka += int(cnt)
    prov = ps.get('PROVINCE_全省'); city = ps.get('CITY_市本级')
    # 石屑行金额（去掉梧桐原有 -5.29）
    sx = None
    for x in (d.get('行') or []):
        if str(x.get('name') or '').strip() == '石屑':
            v = x.get('diff_amount')
            sx = float(v) if v not in (None, '') else 0.0
            break
    rows.append({'本': book, '可算': int(cnt), 'CITY': city, 'PROVINCE': prov,
                 '石屑': sx, '全精度': FULL.get(book, 0.0)})

print('\n%-14s %5s %13s %12s %11s %11s %7s' % ('本','可算','CITY','PROVINCE','石屑行','全精度','差'))
diffs = []
for r in sorted(rows, key=lambda x: x['本']):
    d = None
    if r['石屑'] is not None:
        d = round(r['全精度'] - r['石屑'], 2); diffs.append(d)
    print('%-14s %5d %13s %12s %11s %11s %7s' % (r['本'].replace('白改黑-',''), r['可算'], r['CITY'],
          r['PROVINCE'], r['石屑'], r['全精度'], d))

m = json.load(open(MARKER, encoding='utf-8'))
e = m['批次状态']['expected_after_unfreeze']
e['实际产出_同路径'] = {r['本']: r['PROVINCE'] for r in rows if r['PROVINCE'] not in (None, '')}
e['实际石屑行金额'] = {r['本']: r['石屑'] for r in rows if r['石屑'] is not None}
e['实际石屑合计'] = round(sum(r['石屑'] for r in rows if r['石屑'] is not None), 2)
e['PROVINCE桶合计'] = round(sum(float(r['PROVINCE']) for r in rows if r['PROVINCE'] not in (None, '')), 2)
e['全精度参考合计'] = 940095.07
e['rounding_check'] = {
    '规则': '逐本 ≤15 元、合计 ≤60 元属取整，不判缺陷；超过才查',
    '成因': '表-05 内部除税价取 2 位（137.864078 → 137.86），单价差 69.9341 → 69.93',
    '逐本差': {r['本']: round(r['全精度'] - r['石屑'], 2) for r in rows if r['石屑'] is not None},
    '逐本最大': max(diffs) if diffs else 0,
    '石屑行合计差': round(940095.07 - sum(r['石屑'] for r in rows if r['石屑'] is not None), 2),
    '桶合计差': round(940095.07 - sum(float(r['PROVINCE']) for r in rows if r['PROVINCE'] not in (None, '')), 2),
    '说明': '石屑行合计差即纯取整；桶合计另含梧桐原有 −5.29（棉纱头/氧气），故桶差 = 石屑差 + 5.29',
}
json.dump(m, open(MARKER, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('\n可算合计 =', ka)
print('石屑行合计 =', e['实际石屑合计'], '｜ PROVINCE桶合计 =', e['PROVINCE桶合计'])
print('逐本取整差最大 =', e['rounding_check']['逐本最大'], '｜ 石屑合计差 =', e['rounding_check']['石屑行合计差'], '｜ 桶差 =', e['rounding_check']['桶合计差'])
