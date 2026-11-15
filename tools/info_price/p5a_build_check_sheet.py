# -*- coding: utf-8 -*-
"""P5-a 第 3 步（下）：从 56 条候选里抽 10 条裁行带回图，拼成对照图供目视核单位。
缩放：按该页 OCR 词的最大 y 与渲染图高度比例换算。"""
import csv, json, os, sys
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import fitz
from PIL import Image, ImageDraw, ImageFont

GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUT = os.path.join(GATE, "_p5a_check")
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
DBPDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
os.makedirs(OUT, exist_ok=True)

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
pick = []
for p in ("123", "104", "58"):
    pick += by[p][:4]
pick = pick[:10]
print("抽 %d 条：%s" % (len(pick), [(x["页"], x["名称"][:8]) for x in pick]))

try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 18)
except Exception:
    font = ImageFont.load_default()

doc = fitz.open(DBPDF)
sheets = []
for r in pick:
    p = int(r["页"])
    ws = words[p]
    ymax = max(w["y1"] for w in ws)
    pg = doc[p - 1]
    zoom = 300 / 72.0
    pix = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    sc = img.height / ymax
    tk = [w for w in ws if w["text"].strip() == r["价格"] or
          w["text"].strip() == ("%.2f" % float(r["价格"] or 0))]
    y = (tk[0]["y0"] + tk[0]["y1"]) / 2 if tk else ymax / 2
    y0 = max(0, int((y - 22) * sc)); y1 = min(img.height, int((y + 22) * sc))
    band = img.crop((0, y0, img.width, y1))
    lab = "%s p%s %-18s 价%-8s 取到单位 %-4r 距列心 %s" % (
        r["id"], r["页"], r["名称"][:18], r["价格"], r["取到"], r["距列心"])
    sheets.append((lab, band))
doc.close()

W = 1700
Hs = [24 + b.height + 6 for _, b in sheets]
sheet = Image.new("RGB", (W, sum(Hs)), "white")
d = ImageDraw.Draw(sheet)
yy = 0
for lab, b in sheets:
    d.text((6, yy + 2), lab, fill="black", font=font); yy += 24
    sheet.paste(b.crop((0, 0, min(W, b.width), b.height)), (0, yy)); yy += b.height + 6
p_out = os.path.join(OUT, "sheet.png")
sheet.save(p_out)
print("->", p_out, sheet.size)
