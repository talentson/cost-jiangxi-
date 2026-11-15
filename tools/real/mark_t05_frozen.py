# -*- coding: utf-8 -*-
"""表05 批次冻结标记：在批次标记里落"五绿一红·冻结"状态，防止后人只读数字当已通过。
只写 out\reports\表05_批次标记.json（引擎产物域），不碰 tools\reports。
"""
import json, os, time
p = r'out\reports\表05_批次标记.json'
d = json.load(open(p, encoding='utf-8'))
d['批次状态'] = {
    '状态': '冻结',
    '判据': '六条五绿一红',
    '红项': 'reason 城市归属断言过期 12 处（硬编码在 tools\\reports\\gen_material_diff.py:110-111，重出会原样再生）',
    '红项写域': '计价文书',
    '可引用': True,
    '可定稿': False,
    '禁用表述': '已通过',
    '金额口径': "分口径价差合计['CITY_市本级']（不读 top-level 价差合计，梧桐为 None）",
    'CITY合计': 11055742.03,
    '可算行': 127,
    '解冻条件': '计价文书两件落地后重跑 --all + report_t05_batch.py 六条全绿',
    '标记时间': time.strftime('%Y-%m-%d %H:%M:%S'),
}
json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('OK run_id=%s 状态=%s 可定稿=%s' % (d['run_id'], d['批次状态']['状态'], d['批次状态']['可定稿']))
print('禁用语:', d['批次状态']['禁用表述'], '| 口径:', d['批次状态']['金额口径'])
