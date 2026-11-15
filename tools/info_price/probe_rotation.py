# -*- coding: utf-8 -*-
"""查 2021 各期页面的 /Rotate 与页面宽高，确认标题带裁剪为何落空。"""
import os, sys
sys.stdout.reconfigure(encoding="utf-8")
import fitz
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
PDFS = {}
for dp, _, fs in os.walk(ROOT):
    for f in fs:
        if f.lower().endswith(".pdf"):
            PDFS.setdefault(f, os.path.join(dp, f))
for name, pages in (("江西省材料价格参考信息2021年第6期.pdf", (122, 123, 76)),
                    ("江西省材料价格参考信息2021年第4期.pdf", (69, 94))):
    p = PDFS.get(name)
    if not p:
        print("缺", name); continue
    d = fitz.open(p)
    for pg in pages:
        if pg > d.page_count:
            continue
        page = d[pg - 1]
        print("%s p%-4s rect=%s rotate=%s" % (name[-12:], pg, page.rect, page.rotation))
    d.close()
