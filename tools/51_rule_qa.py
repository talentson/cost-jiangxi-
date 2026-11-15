# -*- coding: utf-8 -*-
"""检查坐标版还原质量：抽 6 条『重大修订』与 4 条『一致』，看 2024 规则文本是否连贯。
再从 blocks 里直接对照同一行的原始块（y 排序），判断是否串行。"""
import json, re, csv, os
from collections import defaultdict

BOXES = r"D:\dsh\计价软件\standards\ocr2024_boxes\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.blocks.jsonl"
OUT = r"D:\dsh\计价软件\out\std2024"

rows = list(csv.DictReader(open(os.path.join(OUT, '判定_计算规则修订.csv'), encoding='utf-8-sig')))
print('规则修订 %d 条；抽样 6 条看 2024 文本：\n' % len(rows))
for x in rows[:6]:
    print('【%s %s】相似度 %s 页 %s' % (x['编码'], x['项目名称'], x['相似度'], x['出处页']))
    print('   2024: %s' % x['2024规则'].replace('\n', ' / ')[:150])
    print('   基线: %s' % x['基线规则'].replace('\n', ' / ')[:120])

full = list(csv.DictReader(open(os.path.join(OUT, 'GBT50854_清单项目_六列.csv'), encoding='utf-8-sig')))
ok = [r for r in full if r['规则判定'] == '一致']
print('\n一致样本 %d 条；抽 4 条：' % len(ok))
for r in ok[:4]:
    print('  %s %s | 2024: %s' % (r['项目编码'], r['项目名称_广联达'], r['工程量计算规则_2024'][:90].replace('\n', ' / ')))
