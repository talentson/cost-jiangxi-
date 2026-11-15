# -*- coding: utf-8 -*-
"""p123 单页 5 行回图（标签与裁图取自同一行对象，避免错位）。"""
import json, os, sys
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import fitz
from PIL import Image, ImageDraw, ImageFont

GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUT = os.path.join(GATE, "_p5b5")
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
S = 2155.0 / 842.0
PAGE = 123
os.makedirs(OUT, exist_ok=True)

g = json.load(open(os.path.join(GATE, "p54_几何.json"), encoding="utf-8")) if False else None
# 直接用 p123 网格（复用 p5b_grid 的产物）
import csv
raw = list(csv.reader(open(os.path.join(GATE, "P5-b_p123_grid_raw.csv"), encoding="utf-8-sig")))
hdr, body = raw[0], raw[1:]
picks = [b for b in body if len(b) > 8 and b[8].strip() and b[8].strip() != "单位"][:5]
doc = fitz.open(PDF)
pg = doc[PAGE - 1]
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 17)
except Exception:
    font = ImageFont.load_default()
sheets = []
for b in picks:
    y0, y1 = float(b[1]), float(b[2])
    pix = pg.get_pixmap(matrix=fitz.Matrix(S, S))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    band = img.crop((0, max(0, int(y0 * S) - 2), img.width, min(img.height, int(y1 * S) + 2)))
    lab = "行%s：序号=%s 名称=%s 规格=%s 单位=%s 价=%s/%s/%s/%s" % (
        b[0], b[4], b[5][:8], b[6][:14], b[8], b[9], b[10], b[11], b[12])
    sheets.append((lab, band))
W = 1560
sheet = Image.new("RGB", (W, sum(24 + im.height + 3 for _, im in sheets)), "white")
d = ImageDraw.Draw(sheet); y = 0
for lab, im in sheets:
    d.text((5, y + 2), lab, fill="black", font=font); y += 24
    sheet.paste(im.crop((0, 0, min(W, im.width), im.height)), (0, y)); y += im.height + 3
p = os.path.join(OUT, "verify5.png")
sheet.save(p)
print("-> %s（%d 行）" % (p, len(sheets)))
for lab, _ in sheets:
    print("   ", lab)
doc.close()
