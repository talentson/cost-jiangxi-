# -*- coding: utf-8 -*-
"""从 P5-b_三页.csv 里取 39 个「单位已取」抽 10 行，按线格行高裁图并标注，供回图核单位。"""
import csv, json, os, sys
from collections import defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import fitz
from PIL import Image, ImageDraw, ImageFont

GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUT = os.path.join(GATE, "_p5b3")
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
S = 2155.0 / 842.0
os.makedirs(OUT, exist_ok=True)
rows = [r for r in csv.DictReader(open(os.path.join(GATE, "P5-b_三页.csv"), encoding="utf-8-sig")) if r["判定"] == "单位已取"]
pick = rows[:: max(1, len(rows) // 10)][:10]

words = defaultdict(list)
with open(J, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        words[d["page"]].append(dict(x0=d["x0"] / S, y0=d["y0"] / S, x1=d["x1"] / S, y1=d["y1"] / S, text=d["text"]))
doc = fitz.open(PDF)
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 17)
except Exception:
    font = ImageFont.load_default()
sheets = []
for r in pick:
    p = int(r["页"]); pg = doc[p - 1]
    hy = set()
    for d in pg.get_drawings():
        for it in d["items"]:
            if it[0] == "l" and abs(it[1].y - it[2].y) < 0.6 and abs(it[1].x - it[2].x) > 15:
                hy.add(round(it[1].y, 1))
            elif it[0] == "re" and it[1].height < 2:
                hy.add(round(it[1].y0, 1))
    HY = sorted(hy)
    key = r["名称"].replace(" ", "")[:4]
    y = None
    for w in words[p]:
        if key and key in w["text"]:
            y = (w["y0"] + w["y1"]) / 2
            break
    if y is None:
        continue
    above = [v for v in HY if v <= y]; below = [v for v in HY if v >= y]
    if not above or not below:
        continue
    y0, y1 = max(above), min(below)
    pix = pg.get_pixmap(matrix=fitz.Matrix(S, S))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    band = img.crop((0, max(0, int(y0 * S) - 2), img.width, min(img.height, int(y1 * S) + 2)))
    sheets.append(("%s p%s %-16s 库内%-4r 线格%-4r" % (r["id"], r["页"], r["名称"][:16], r["库内单位"], r["线格单位"]), band))
W = 1560
sheet = Image.new("RGB", (W, sum(22 + b.height + 3 for _, b in sheets)), "white")
d = ImageDraw.Draw(sheet); yy = 0
for lab, b in sheets:
    d.text((5, yy + 2), lab, fill="black", font=font); yy += 22
    sheet.paste(b.crop((0, 0, min(W, b.width), b.height)), (0, yy)); yy += b.height + 3
out = os.path.join(OUT, "verify10.png")
sheet.save(out)
print("-> %s（%d 行）" % (out, len(sheets)))
doc.close()
