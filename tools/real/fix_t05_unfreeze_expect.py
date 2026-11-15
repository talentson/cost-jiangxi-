# -*- coding: utf-8 -*-
import json
p = r'out\reports\表05_批次标记.json'
d = json.load(open(p, encoding='utf-8'))
e = d['批次状态']['expected_after_unfreeze']
prov = dict(e['PROVINCE_delta_by_book'])
prov['梧桐路'] = 331.19
e['PROVINCE_delta_by_book'] = prov
e['PROVINCE_delta_total'] = round(sum(prov.values()), 2)
e['PROVINCE_total_conflict'] = {
    '数据侧声明合计': 74387.48,
    '逐本加总': round(sum(prov.values()), 2),
    '差': round(74387.48 - sum(prov.values()), 2),
    '说明': '数据侧 11 个数逐个加总得 74,387.46，与其声明 74,387.48 差 0.02；梧桐 331.19+(-5.29)=325.90 自洽，故取逐本数，声明合计待数据侧复核',
}
e['PROVINCE_wutong'] = {'before': -5.29, 'after': 325.90, 'delta': 331.19}
json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('逐本合计 =', e['PROVINCE_delta_total'])
print('声明 74,387.48 差 = +%.2f' % (74387.48 - e['PROVINCE_delta_total']))
print('梧桐 delta=331.19 → after=%.2f' % (-5.29 + 331.19))
