# -*- coding: utf-8 -*-
"""诊断坐标块里「计量单位」的分布：是否纵向合并、x 范围、每页数量 vs 编码数。"""
import json, re
from collections import Counter, defaultdict

P = r"D:\dsh\计价软件\standards\ocr2024_boxes\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.blocks.jsonl"
UNIT_RE = re.compile(r'^(m2|m3|m²|m³|㎡|㎥|m|个|台|套|根|件|樘|t|kg|座|处|项|组|块|只|副|束|榀|张|条|间|延长米|\d+m|\d+m2|\d+m3)$')

blocks = [json.loads(l) for l in open(P, encoding='utf-8') if l.strip()]
by_page = defaultdict(list)
for b in blocks:
    by_page[b['page']].append(b)

# 所有单位样式块的 x 分布
unit_blocks = [b for b in blocks if UNIT_RE.match(b['text'].strip())]
print('单位样式块 %d 个' % len(unit_blocks))
xs = Counter(round(b['x0'] / 50) * 50 for b in unit_blocks)
print('x0 分组:', sorted(xs.items())[:20])

# x 在 700-950（单位列）的短块
cand = [b for b in blocks if 700 <= b['x0'] <= 950 and len(b['text'].strip()) <= 8]
print('\nx∈[700,950] 且短文本的块 %d 个，文本分布 top20:' % len(cand))
print(Counter(b['text'].strip() for b in cand).most_common(20))

# 每页编码数 vs 单位列块数
print('\n页 | 编码数 | 单位列短块数')
for p in sorted(by_page):
    bs = by_page[p]
    codes = [b for b in bs if re.match(r'^\d{9}$', b['text'].strip())]
    us = [b for b in bs if 700 <= b['x0'] <= 950 and len(b['text'].strip()) <= 8]
    if codes:
        print('%3d | %3d | %3d' % (p, len(codes), len(us)))
