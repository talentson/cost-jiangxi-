# -*- coding: utf-8 -*-
"""定位 2021 各期 PDF 路径（避免 PowerShell 内联中文路径的代码页问题）。"""
import glob
import os
import sys

BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
sys.stdout.reconfigure(encoding="utf-8")
dirs = sorted([d for d in glob.glob(os.path.join(BASE, "2021-*")) if os.path.isdir(d)])
print("dirs", len(dirs))
for d in dirs:
    pdfs = glob.glob(os.path.join(d, "*.pdf"))
    sub = []
    if not pdfs:
        for root, _dirs, files in os.walk(d):
            for f in files:
                if f.lower().endswith(".pdf"):
                    sub.append(os.path.join(root, f))
    print(os.path.basename(d), "| top_pdf", len(pdfs), "| walk_pdf", len(sub))
    for p in (pdfs or sub)[:3]:
        print("   ", os.path.relpath(p, d), round(os.path.getsize(p) / 1e6, 1), "MB")
