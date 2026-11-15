# -*- coding: utf-8 -*-
"""诊断 2026-06：为何只解析到第 20 页。逐页看文字层长度/图片数/页面尺寸。"""
import os, sys
sys.stdout.reconfigure(encoding="utf-8")
import pymupdf

BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
d = next(os.path.join(BASE, n) for n in os.listdir(BASE) if n.startswith("2026-07-06"))
pdf = os.path.join(d, next(f for f in os.listdir(d) if f.lower().endswith(".pdf")))
doc = pymupdf.open(pdf)
print("pdf:", os.path.basename(pdf), "pages:", doc.page_count)
for p in list(range(15, 30)):
    page = doc[p]
    t = page.get_text("text").strip()
    print("  p%-3d 文字 %5d 字  图片 %d  尺寸 %.0fx%.0f  首行 %r"
          % (p + 1, len(t), len(page.get_images()), page.rect.width, page.rect.height,
             (t.splitlines()[0][:30] if t else "")))
doc.close()
