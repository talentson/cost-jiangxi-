# -*- coding: utf-8 -*-
"""查「装配式夹心保温板 3508.2 vs 1」这两条在库内的实际行与所在页数值列。"""
import os, sys
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
import fitz

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
PDF = {}
for dp, _, fs in os.walk(ROOT):
    for f in fs:
        if f.lower().endswith(".pdf"):
            PDF.setdefault(f, os.path.join(dp, f))
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
cur = con.cursor()
rows = [dict(r) for r in cur.execute("""select issue,page,seq,name,ifnull(spec,'') spec,unit,price,city
        from info_price where (name like '%夹心%' or name like '%保温板%') and (price>3000 or price<=1)
        order by price desc limit 12""")]
print("命中 %d 行：" % len(rows))
for r in rows:
    print("  %-10s p%-4s seq%-5r %-24s %-10s %-4r 价%-10s %s"
          % (r["issue"][:10], r["page"], r["seq"], r["name"][:24], r["spec"][:10],
             r["unit"], r["price"], r["city"]))
if rows:
    r0 = rows[0]
    src = cur.execute("select distinct src_pdf from info_price where issue=?", (r0["issue"],)).fetchone()[0]
    path = PDF.get(src)
    print("\n原页核对：%s p%s" % (os.path.basename(src), r0["page"]))
    if path:
        doc = fitz.open(path)
        pg = doc[r0["page"] - 1]
        ws = [(w[4], round(w[0]), round(w[1])) for w in pg.get_text("words")]
        key = r0["name"][:5]
        band = [w for w in ws if key in w[0]]
        print("  含『%s』词 %d 个" % (key, len(band)))
        if band:
            y = band[0][2]
            line = sorted([w for w in ws if abs(w[2] - y) <= 6])
            print("  该行全文：%s" % " | ".join(w[0] for w in line)[:400])
        doc.close()
con.close()
