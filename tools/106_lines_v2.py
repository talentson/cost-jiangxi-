# -*- coding: utf-8 -*-
"""横线检测 v2：300dpi + 长连续暗段判据，输出表格横线(pt)，用于行带定位。"""
import json
import numpy as np
try:
    import pymupdf as fitz
except Exception:
    import fitz

CASES = [
    ('房建', r"D:\dsh\计价软件\standards\official\2024\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.pdf", 14),
    ('仿古', r"D:\dsh\计价软件\standards\official\2024\仿古建筑工程工程量计算标准-GBT50855-2024.pdf", 14),
    ('市政', r"D:\dsh\计价软件\standards\official\2024\市政工程工程量计算标准-GBT50857-2024.pdf", 12),
]
DPI = 300
for name, pdf, page in CASES:
    doc = fitz.open(pdf)
    pg = doc[page - 1]
    pix = pg.get_pixmap(dpi=DPI, colorspace=fitz.csGRAY)
    a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    dark = a < 120
    # 每行最长连续暗段占页宽比例
    frac = dark.mean(axis=1)
    cand = [i for i, v in enumerate(frac) if v > 0.30]
    out = []
    for i in cand:
        if out and i - out[-1][-1] <= 3:
            out[-1].append(i)
        else:
            out.append([i])
    ys = [float(np.mean(g)) / DPI * 72.0 for g in out]
    doc.close()
    print('==', name, 'p', page, 'size', pix.width, pix.height)
    print('  横线(pt):', [round(y, 1) for y in ys])
    print('  间距:', [round(ys[i + 1] - ys[i], 1) for i in range(len(ys) - 1)])
