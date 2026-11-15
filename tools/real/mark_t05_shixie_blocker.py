# -*- coding: utf-8 -*-
"""补解冻预登记：石屑真实阻塞点、闸的基数、0.02 取整说明。只写 out\reports\表05_批次标记.json"""
import json
p = r'out\reports\表05_批次标记.json'
d = json.load(open(p, encoding='utf-8'))
e = d['批次状态']['expected_after_unfreeze']

e['PROVINCE_delta_total'] = 74387.48
e['PROVINCE_delta_total_note'] = (
    '74,387.48 是未取整逐本求和；按 2 位小数逐本相加得 74,387.46，'
    '差 0.02 仅来自打印取整，不是缺陷，不得据差额改数')
e.pop('PROVINCE_total_conflict', None)

e['shixie_blocker'] = {
    '结论': '石屑当前不在比值闸被拦，而是在比值闸之前就被 SCOPE_BLOCK_IDS 撤出',
    '位置': 'tools\\reports\\gen_material_diff.py:223-227 定义，983 行判定，早于 995 行倍数闸',
    '命中项': 'SCOPE_BLOCK_IDS["148821"] = 石屑 —— 全省口径价（p77 页首章节「市政材料」，无城市名）',
    '问题': '说明文字已改成「全省口径价」，但仍作为归属不符撤出 → 只改文字不改判定，重出后 PROVINCE 不会变，正是假通过模式①',
    '解冻所需动作': '删除 SCOPE_BLOCK_IDS["148821"]（属改命中集合·规则②，须预登记+重出）',
    '写域': '计价文书',
}
e['ratio_gate_basis'] = {
    '基数': '基期价 budget_price（不是预算价 market_price）',
    '证据': 'gen_material_diff.py:803 bp=D(r["budget_price"])；996-998 ratio=max(info/bp,bp/info)',
    '石屑实测': '基期 67.93 / 省价除税 125.6637 → 1.85 倍，≤3 过闸；13 本同值（qty 不同）',
    '注意': '若误用预算价 120.13 则算得 1.05 倍，同样过闸——石屑看不出差别，但乳化沥青 1.43(基期) vs 1.09(预算) 会差，判据必须写死基期价',
}
json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('写盘 OK；expected_after_unfreeze 字段：')
for k in e: print('  -', k)
