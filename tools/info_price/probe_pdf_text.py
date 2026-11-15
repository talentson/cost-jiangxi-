# -*- coding: utf-8 -*-
"""测试 2021 期 PDF 文字层质量：打印某页的 get_text('words') 前 60 个（坐标+文字），
判断数字/单位/中文是否可读（2016-2022 传说是自定义字库乱码，需实测）。"""
import os, sys
sys.stdout.reconfigure(encoding="utf-8")
import pymupdf

BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
issue, pno = sys.argv[1], int(sys.argv[2])
month = int(issue.split("-")[1])
d = next(os.path.join(BASE, n) for n in os.listdir(BASE)
         if n.startswith(issue[:4]) and ("第%d期" % month) in n)
pdf = os.path.join(d, next(f for f in os.listdir(d) if f.lower().endswith(".pdf")))
doc = pymupdf.open(pdf)
p = doc[pno - 1]
print("rotation", p.rotation, "rect", p.rect)
words = p.get_text("words")
print("words=%d" % len(words))
for w in words[:60]:
    print("x0=%6.1f y0=%6.1f x1=%6.1f y1=%6.1f %r" % (w[0], w[1], w[2], w[3], w[4]))
