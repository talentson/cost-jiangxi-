# -*- coding: utf-8 -*-
"""渲染 2021 某期某页为 PNG（200dpi，与 OCR 同分辨率），用于回原件比对。
用法：python render_2021_page.py <期号月 2021-06> <页码> [缩放=2.7778]
输出：out\\信息价\\_pages\\<期>-p<页>.png
"""
import os, sys
sys.stdout.reconfigure(encoding="utf-8")
try:
    import fitz  # PyMuPDF
except ImportError:
    print("NO_PYMUPDF"); raise SystemExit(3)

BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
OUT = r"D:\dsh\计价软件\out\信息价\_pages"
issue, pno = sys.argv[1], int(sys.argv[2])
zoom = float(sys.argv[3]) if len(sys.argv) > 3 else 2.7778
month = int(issue.split("-")[1])
d = None
for name in os.listdir(BASE):
    if name.startswith("%s-" % issue[:4]) and ("第%d期" % month) in name:
        d = os.path.join(BASE, name)
        break
if not d:
    print("NO_DIR", issue); raise SystemExit(2)
pdfs = [f for f in os.listdir(d) if f.lower().endswith(".pdf")]
pdf = os.path.join(d, pdfs[0])
doc = fitz.open(pdf)
page = doc[pno - 1]
pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
os.makedirs(OUT, exist_ok=True)
out = os.path.join(OUT, "%s-p%d.png" % (issue, pno))
pix.save(out)
print("saved %s size=%dx%d pages=%d" % (out, pix.width, pix.height, doc.page_count))
