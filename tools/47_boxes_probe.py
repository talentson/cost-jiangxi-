# -*- coding: utf-8 -*-
"""检查坐标 OCR blocks：结构、页分布、表头块位置、单位列块。"""
import json, io, sys
from collections import Counter, defaultdict

P = r"D:\dsh\计价软件\standards\ocr2024_boxes\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.blocks.jsonl"

blocks = []
bad = 0
for ln in open(P, encoding='utf-8'):
    ln = ln.strip()
    if not ln:
        continue
    try:
        d = json.loads(ln)
    except Exception:
        bad += 1
        continue
    blocks.append(d)
print('块数', len(blocks), '解析失败', bad)
print('字段', sorted(blocks[0].keys()))
print('样例:', blocks[0])
pages = Counter(b['page'] for b in blocks)
print('页数', len(pages), '每页块数 min/max/avg',
      min(pages.values()), max(pages.values()), round(sum(pages.values())/len(pages), 1))

def show(page, pred=None, limit=40):
    bs = [b for b in blocks if b['page'] == page]
    bs.sort(key=lambda b: (round(b['y0']), b['x0']))
    print('\n== 第 %d 页（%d 块）==' % (page, len(bs)))
    for b in bs[:limit]:
        t = b['text'].replace('\n', ' ')
        print('  x0=%7.1f y0=%6.1f x1=%7.1f y1=%6.1f s=%.4f  %s' % (b['x0'], b['y0'], b['x1'], b['y1'], b['score'], t[:46]))

show(40)
show(14)
