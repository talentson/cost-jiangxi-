# -*- coding: utf-8 -*-
"""定位横版列错位：打印某期某页「非泵送砼」那几行的全部词与坐标，看数字落在哪列。
用法：python probe_layout_shift.py 2026-05-08 19 20
"""
import os, sys
sys.stdout.reconfigure(encoding="utf-8")
import pymupdf
BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"


def find_pdf(prefix):
    d = next(os.path.join(BASE, n) for n in os.listdir(BASE) if n.startswith(prefix))
    return os.path.join(d, next(f for f in os.listdir(d) if f.lower().endswith(".pdf")))


prefix = sys.argv[1]
pages = [int(x) for x in sys.argv[2:]]
doc = pymupdf.open(find_pdf(prefix))
for pno in pages:
    page = doc[pno - 1]
    words = page.get_text("words")
    print("\n===== %s p%d（%dx%d）=====" % (prefix, pno, page.rect.width, page.rect.height))
    # 表头
    for w in sorted(words, key=lambda w: (w[1], w[0]))[:22]:
        print("  y=%5.1f x=%5.1f %r" % (w[1], w[0], w[4]))
    # 非泵送砼 所在行
    hits = [w for w in words if "非泵送砼" in w[4] or "C20" in w[4] or "C25" in w[4]]
    for h in hits[:3]:
        yc = (h[1] + h[3]) / 2
        band = sorted([w for w in words if abs((w[1] + w[3]) / 2 - yc) < 8], key=lambda w: w[0])
        print("  --- 行 y≈%.0f：%s" % (yc, " | ".join("%s@%.0f" % (w[4], w[0]) for w in band)))
doc.close()
