# -*- coding: utf-8 -*-
"""把解冻后的双向对账预登记写进表05批次标记（结构化字段，重出脚本可直接取用）。
只写 out\reports\表05_批次标记.json。
"""
import json
p = r'out\reports\表05_批次标记.json'
d = json.load(open(p, encoding='utf-8'))

st = d.setdefault('批次状态', {})
prov = {
    '丰源路': 6919.98, '兴园路': 18928.20, '创元路': 3712.10, '合盛路': 9950.64,
    '正佳路': 10555.84, '滨江西路': 6672.78, '瓷苑路': 6077.13, '长城创域路': 8391.33,
    '长虹路': 2848.27, '龙井路': 0.00,
}
st['解冻条件'] = '计价文书两件落地后重跑 --all + report_t05_batch.py 六条全绿'
st['expected_after_unfreeze'] = {
    'CITY_total': 11055742.03,
    'CITY_total_rule': '不进不出：13本合计必须仍为 11,055,742.03（读分口径 CITY_市本级）',
    'PROVINCE_delta_by_book': prov,
    'PROVINCE_delta_total': round(sum(prov.values()), 2),
    'PROVINCE_wutong': {'before': -5.29, 'after': 325.90},
    'PROVINCE_note': '石屑 id=148821 p77 142.0 m3 同单位同档 1.18倍 → 从「归属不符·非本市口径」改判「可算·进PROVINCE」',
    'PROVINCE_zero_books_rule': '龙井路 0.00 属正常：石屑 qty=None、状态「无用量·不计」，不是漏算',
    'dual_check': 'CITY 未变 且 PROVINCE 按上表变化，两者同时成立才算解冻通过；只绿六条判据不足以判定',
    'false_pass_modes': [
        '六条全绿 + CITY 未变 + PROVINCE 未变 → 硬编码只改了字、判定仍挂在别处',
        'PROVINCE 变了 + CITY 也变 → 连带改了别的（石屑不该动 CITY）',
    ],
}
json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
e = st['expected_after_unfreeze']
print('CITY_total      =', e['CITY_total'])
print('PROVINCE_delta  =', e['PROVINCE_delta_total'], '（%d 本有值 + 龙井 0）' % len(prov))
print('梧桐 PROVINCE   =', e['PROVINCE_wutong'])
print('false_pass_modes=', len(e['false_pass_modes']), '条')
