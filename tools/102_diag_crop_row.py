# -*- coding: utf-8 -*-
"""定位错行排查：房建 p14，找 010101001 的块、页面编码序列、裁图行带。"""
import json

BOX = r"D:\dsh\计价软件\standards\ocr2024_boxes\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.blocks.jsonl"
bl = [json.loads(l) for l in open(BOX, encoding='utf-8') if l.strip()]
page = 14
bs = [b for b in bl if b['page'] == page]
print('p14 块', len(bs))
print('含 010101001 的块:')
for b in bs:
    if '010101001' in b['text']:
        print('  y=%.0f-%.0f x=%.0f-%.0f %r' % (b['y0'], b['y1'], b['x0'], b['x1'], b['text']))
ys = sorted(b['y0'] for b in bs if b['text'].strip().isdigit() and len(b['text'].strip()) == 9)
print('页面 9 位编码块 y:', [round(y) for y in ys])
print('其中每块的文本:')
for b in sorted([b for b in bs if b['text'].strip().isdigit() and len(b['text'].strip()) == 9], key=lambda b: b['y0']):
    print('  y=%.0f x=%.0f %s' % (b['y0'], b['x0'], b['text'].strip()))
