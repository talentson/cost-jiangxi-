# -*- coding: utf-8 -*-
"""把 2021-06 涉及硬错误的 35 页渲染成 400dpi PNG，供 Unlimited-OCR-2 识别。
输出：D:\dsh\计价软件\_tmp\p06_400\<page>.png + pages.txt（页清单）
"""
import os, sys
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
import fitz

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
OUT = r"D:\dsh\计价软件\_tmp\p06_400"
os.makedirs(OUT, exist_ok=True)
con = sqlite3.connect(DB)
pages = [r[0] for r in con.execute("""select distinct page from info_price
        where issue='2021-06' and ifnull(hard_error,'')<>'' order by page""")]
src = con.execute("select distinct src_pdf from info_price where issue='2021-06'").fetchone()[0]
con.close()
PDF = None
root = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
for dp, _, fs in os.walk(root):
    if src in fs:
        PDF = os.path.join(dp, src)
        break
print("PDF:", PDF)
doc = fitz.open(PDF)
print("页数", doc.page_count, "目标页", len(pages))
zoom = 400 / 72.0
made = []
for p in pages:
    if not (1 <= p <= doc.page_count):
        print("  跳过 p%s（超出页数）" % p)
        continue
    pg = doc[p - 1]
    pix = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    fp = os.path.join(OUT, "%03d.png" % p)
    pix.save(fp)
    made.append(p)
doc.close()
with open(os.path.join(OUT, "pages.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(str(p) for p in made))
print("渲染 %d 页 -> %s" % (len(made), OUT))
