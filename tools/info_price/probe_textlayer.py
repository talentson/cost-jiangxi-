# -*- coding: utf-8 -*-
"""探：151 个 7 列页与已知全省页是否有 PDF 文字层（若可 get_text，表头直接可读）。"""
import os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
import fitz
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
PDFI = {}
for dp, _, fs in os.walk(ROOT):
    for f in fs:
        if f.lower().endswith(".pdf"):
            PDFI.setdefault(f, os.path.join(dp, f))
con = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
src = {}
for i, p, s in con.execute("select issue,page,src_pdf from info_price group by issue,page"):
    src[(i, int(p))] = s
con.close()

tests = [("2021-04", 82), ("2021-04", 83), ("2021-06", 140), ("2021-12", 172),
         ("2021-06", 76), ("2021-06", 123), ("2021-04", 23)]
for iss, pg in tests:
    pdf = PDFI.get(src.get((iss, pg), ""))
    if not pdf:
        print(iss, pg, "无PDF"); continue
    doc = fitz.open(pdf); p = doc[pg - 1]
    t = p.get_text("text").strip()
    ncols = 0
    for d in p.get_drawings():
        pass
    print("=" * 60)
    print("%s p%d  %s  文字层字符数=%d" % (iss, pg, os.path.basename(pdf)[:40], len(t)))
    if t:
        print(t[:300].replace("\n", " / "))
    doc.close()
