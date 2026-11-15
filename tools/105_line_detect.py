# -*- coding: utf-8 -*-
"""在渲染页上检测表格横线，解算 OCR 块坐标 -> PDF 点 的线性映射，并打印行界。

输出：每页横线（pt）、按行界的行带，以及用 OCR 编码块 y 拟合的 (scale, offset)。
"""
import json, os, sys
try:
    import pymupdf as fitz
except Exception:
    import fitz
import numpy as np

OUT = r"D:\dsh\计价软件\out\std2024\试点150"
CSS = [
    ('房建', r"D:\dsh\计价软件\standards\ocr2024_boxes\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.blocks.jsonl",
     r"D:\dsh\计价软件\standards\official\2024\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.pdf", 14),
    ('仿古', r"D:\dsh\计价软件\standards\ocr2024_boxes\仿古建筑工程工程量计算标准-GBT50855-2024.blocks.jsonl",
     r"D:\dsh\计价软件\standards\official\2024\仿古建筑工程工程量计算标准-GBT50855-2024.pdf", 14),
]


def hlines(pdf, page, dpi=150):
    doc = fitz.open(pdf)
    pg = doc[page - 1]
    pix = pg.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
    a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    dark = (a < 128).mean(axis=1)
    rows = [i for i, v in enumerate(dark) if v > 0.45]
    # 聚簇
    out = []
    for i in rows:
        if out and i - out[-1][-1] <= 2:
            out[-1].append(i)
        else:
            out.append([i])
    ys = [float(sum(g)) / len(g) / dpi * 72.0 for g in out]
    doc.close()
    return ys


for name, box, pdf, page in CSS:
    print('==', name, 'p', page)
    ys_pt = hlines(pdf, page)
    print('  横线(pt):', [round(y, 1) for y in ys_pt])
    bl = [json.loads(l) for l in open(box, encoding='utf-8') if l.strip()]
    codes = sorted([b['y0'] for b in bl if b['page'] == page and b['text'].strip().isdigit()
                    and len(b['text'].strip()) == 9])
    print('  OCR 编码块 y:', [round(y) for y in codes])
    # 用横线间距和 OCR 编码间距拟合：行高比
    if len(codes) >= 2 and len(ys_pt) >= 2:
        print('  横线间距样本:', [round(ys_pt[i + 1] - ys_pt[i], 1) for i in range(min(6, len(ys_pt) - 1))])
        print('  OCR 编码间距:', [round(codes[i + 1] - codes[i]) for i in range(len(codes) - 1)])
