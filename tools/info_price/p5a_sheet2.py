# -*- coding: utf-8 -*-
"""P5-a 回图校准：按 OCR 原始比例 2.56 px/pt 渲染（184dpi），直接用 OCR y 坐标裁行带。"""
import csv, json, os, sys
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import fitz
from PIL import Image, ImageDraw, ImageFont

GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUT = os.path.join(GATE, "_p5a_check")
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
os.makedirs(OUT, exist_ok=True)
SCALE = 2155.0 / 842.0   # 横版页宽带换算，竖版页同分辨率

words = defaultdict(list)
with open(J, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        words[d["page"]].append(d)
cands = [r for r in csv.DictReader(open(os.path.join(GATE, "p5a_candidates.csv"), encoding="utf-8-sig"))
         if r["判定"] == "候选"]
by = defaultdict(list)
for r in cands:
    by[r["页"]].append(r)
pick = (by["123"][:4] + by["104"][:3] + by["58"][:3])[:10]

try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 18)
except Exception:
    font = ImageFont.load_default()
doc = fitz.open(PDF)
sheets = []
for r in pick:
    p = int(r["页"]); ws = words[p]
    tk = [w for w in ws if w["text"].strip().replace(",", "") == r["价格"]]
    y = (tk[0]["y0"] + tk[0]["y1"]) / 2 if tk else None
    pg = doc[p - 1]
    pix = pg.get_pixmap(matrix=fitz.Matrix(SCALE, SCALE))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    if y is None:
        lab = "%s p%s %-16s 价格框未命中" % (r["id"], r["页"], r["名称"][:16])
        sheets.append((lab, None)); continue
    y0 = max(0, int(y) - 26); y1 = min(img.height, int(y) + 26)
    band = img.crop((0, y0, img.width, y1))
    lab = "%s p%s %-16s 价%-8s 取到 %-4r 距心 %s" % (r["id"], r["页"], r["名称"][:16],
                                                    r["价格"], r["取到"], r["距列心"])
    sheets.append((lab, band))
doc.close()
W = 1560
Hs = [24 + (b.height if b else 40) + 6 for _, b in sheets]
sheet = Image.new("RGB", (W, sum(Hs)), "white")
d = ImageDraw.Draw(sheet)
yy = 0
for lab, b in sheets:
    d.text((6, yy + 2), lab, fill="black", font=font); yy += 24
    if b:
        sheet.paste(b.crop((0, 0, min(W, b.width), b.height)), (0, yy)); yy += b.height + 6
    else:
        d.text((6, yy + 6), "(未命中)", fill="red", font=font); yy += 46
p = os.path.join(OUT, "sheet2.png")
sheet.save(p)
print("->", p, sheet.size)
