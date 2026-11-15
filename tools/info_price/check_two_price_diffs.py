# -*- coding: utf-8 -*-
"""两条价差定性：防水卷材 单层 30 vs 24、装配式夹心保温板 3508.2 vs 1。
在库内找同 (名称,规格) 各城市行，并在原 PDF 该页列出该行的全部数值列，判断是否串列。
"""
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

for kw in ("防水卷材", "夹心保温板"):
    print("\n===== %s =====" % kw)
    rows = [dict(r) for r in cur.execute("""select issue,page,seq,name,ifnull(spec,'') spec,unit,price,city
            from info_price where name like ? and (spec like '%单层%' or price in (24,30,3508.2,1))
            order by issue,page,seq""", ("%" + kw + "%",))]
    for r in rows[:12]:
        print("  %-10s p%-4s seq%-5r %-22s %-10s %-4r 价%-10s %s"
              % (r["issue"][:10], r["page"], r["seq"], r["name"][:22], r["spec"][:10],
                 r["unit"], r["price"], r["city"]))
    if not rows:
        continue
    # 原页全部数字列
    r0 = rows[0]
    src = cur.execute("select distinct src_pdf from info_price where issue=?", (r0["issue"],)).fetchone()[0]
    path = PDF.get(src)
    if not path:
        print("   （无 PDF：%s）" % src); continue
    doc = fitz.open(path)
    pg = doc[r0["page"] - 1]
    ws = [(w[4], round(w[0]), round(w[1])) for w in pg.get_text("words")]
    key = r0["name"][:4]
    band = [w for w in ws if key and key in w[0]]
    print("   原页 p%s 含『%s』的词 %d 个，前 5：%s" % (r0["page"], key, len(band), band[:5]))
    if band:
        y = band[0][2]
        line = sorted([w for w in ws if abs(w[2] - y) <= 6])
        nums = [w[0] for w in line if w[0].replace(".", "").replace(",", "").isdigit()]
        print("   该行数值列：%s" % nums[:14])
    doc.close()
con.close()
