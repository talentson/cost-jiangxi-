# -*- coding: utf-8 -*-
"""85 条「单位量级错标」抽 10 条回图：裁出原行带拼对照图，供目视核 块/千块、T/t、吨.天/t·日。

选样：按族分层，优先覆盖 块↔千块、T/t、复合单位三类，各取足量。
输出：_gate/_ucheck85/sheet.png + sample10.csv
"""
import os, sys
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import csv, sqlite3
import fitz
from PIL import Image, ImageDraw, ImageFont
from split_unit_magnitude import fix  # 复用已算好的 85 条（导入即重算，无副作用）

OUT = r"D:\dsh\计价软件\out\信息价\_gate\_ucheck85"
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
os.makedirs(OUT, exist_ok=True)
PDF = {}
for dp, _, fs in os.walk(ROOT):
    for f in fs:
        if f.lower().endswith(".pdf"):
            PDF.setdefault(f, os.path.join(dp, f))

def kind(u):
    u = (u or "").replace(" ", "")
    if u in ("块",):
        return "A块"
    if u in ("T", "t", "吨"):
        return "B吨"
    if any(x in u for x in (".", "·")):
        return "C复合"
    return "D其他"

picked, seen = [], {}
for r, fam, m, ratio, f in fix:
    k = kind(r["unit"])
    if seen.get(k, 0) >= 4:
        continue
    seen[k] = seen.get(k, 0) + 1
    picked.append((r, fam, m, ratio, f))
    if len(picked) >= 10:
        break

con = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
con.row_factory = sqlite3.Row
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 18)
except Exception:
    font = ImageFont.load_default()

sheets, recs = [], []
for r, fam, m, ratio, f in picked:
    src = con.execute("select distinct src_pdf from info_price where issue=?", (r["issue"],)).fetchone()[0]
    path = PDF.get(src)
    band = None
    if path:
        doc = fitz.open(path)
        pg = doc[r["page"] - 1]
        rects = pg.search_for(r["name"][:8]) or pg.search_for(r["name"][:4])
        if rects:
            rc = rects[0]
            zoom = 300 / 72.0
            pix = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=fitz.Rect(
                0, max(0, rc.y0 - 6), pg.rect.width, min(pg.rect.height, rc.y1 + 6)))
            band = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        doc.close()
    lab = "%02d %-9s p%-4s %-20s | 库单位 %-5r 价%-9s | 族中位 %.2f ×%.0f" % (
        len(recs) + 1, r["issue"][:9], r["page"], r["name"][:20], r["unit"], r["price"], m, ratio)
    recs.append(dict(序=len(recs) + 1, 期次=r["issue"], 页=r["page"], 名称=r["name"], 规格=r["spec"],
                     库单位=r["unit"], 价格=r["price"], 族=fam, 族中位=round(m, 4),
                     倍数=round(ratio, 1), 换算因子=f, 裁图="ok" if band else "失败"))
    sheets.append((lab, band))

with open(os.path.join(OUT, "sample10.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(recs[0].keys()))
    w.writeheader(); w.writerows(recs)

W = 1600
hs = [(24 + (b.height if b else 40) + 6) for _, b in sheets]
sheet = Image.new("RGB", (W, sum(hs)), "white")
d = ImageDraw.Draw(sheet)
y = 0
for lab, b in sheets:
    d.text((6, y + 2), lab, fill="black", font=font)
    y += 24
    if b:
        sheet.paste(b.crop((0, 0, min(W, b.width), b.height)), (0, y))
        y += b.height + 6
    else:
        d.text((6, y + 4), "(原图未定位)", fill="red", font=font)
        y += 46
p = os.path.join(OUT, "sheet.png")
sheet.save(p)
print("抽 %d 条，拼图 -> %s" % (len(recs), p))
for x in recs:
    print("  %02d %-9s p%-4s %-20s 库单位%-5r 价%-9s %s" % (x["序"], x["期次"][:9], x["页"],
          x["名称"][:20], x["库单位"], x["价格"], x["裁图"]))
con.close()
