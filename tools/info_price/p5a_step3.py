# -*- coding: utf-8 -*-
"""P5-a 第 3 步：p58/p104/p123 共 57 行，按「价格串锚点 + 行线定行 + 单位列竖线定列」取单位，
抽 10 行按行线裁图，供回图核验。
"""
import csv, json, os, sys
from collections import defaultdict, Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
import fitz
from PIL import Image, ImageDraw, ImageFont
from gate_units import unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUT = os.path.join(GATE, "_p5a3")
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
S = 2155.0 / 842.0
PAGES = (58, 104, 123)
os.makedirs(OUT, exist_ok=True)
TOK = {"t", "kg", "m", "m2", "m3", "l", "个", "套", "块", "千块", "张", "根", "樘", "吨", "米",
       "立方米", "平方米", "千克", "公斤", "株", "芽", "丛", "节", "支", "箱", "棵", "束", "盆",
       "袋", "包", "筒", "盘", "捆", "副", "对", "片", "座", "kwh", "度", "月", "次", "项", "天",
       "m²", "m³"}

words = defaultdict(list)
with open(J, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        if d["page"] in PAGES:
            words[d["page"]].append(dict(x0=d["x0"] / S, x1=d["x1"] / S, y0=d["y0"] / S,
                                         y1=d["y1"] / S, text=d["text"]))
doc = fitz.open(PDF)
grid = {}
for p in PAGES:
    pg = doc[p - 1]
    hy, vx = set(), set()
    for d in pg.get_drawings():
        for it in d["items"]:
            if it[0] == "l":
                a, b = it[1], it[2]
                if abs(a.y - b.y) < 0.6 and abs(a.x - b.x) > 20:
                    hy.add(round(a.y, 1))
                elif abs(a.x - b.x) < 0.6 and abs(a.y - b.y) > 8:
                    vx.add(round(a.x, 1))
            elif it[0] == "re":
                r = it[1]
                if r.height < 2:
                    hy.add(round(r.y0, 1))
                if r.width < 2:
                    vx.add(round(r.x0, 1))
    m = lambda v: [x for i, x in enumerate(sorted(v)) if i == 0 or x - sorted(v)[i - 1] > 1.2]
    grid[p] = (m(hy), m(vx))

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select id,page,seq,name,ifnull(spec,'') spec,price,ifnull(unit,'') unit,
        hard_error from info_price where issue='2021-06' and page in (58,104,123)
        and ifnull(hard_error,'')<>'' order by page,seq""" )]
con.close()

recs = []
for r in rows:
    p = r["page"]; hy, vx = grid[p]; ws = words[p]
    uh = [w for w in ws if w["text"].strip() == "单位"]
    if not uh:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 行带="", 判定="无单位表头")); continue
    uc = (uh[0]["x0"] + uh[0]["x1"]) / 2
    left = max([x for x in vx if x < uc], default=uc - 40)
    right = min([x for x in vx if x > uc], default=uc + 40)
    tk = ("%g" % float(r["price"])) if r["price"] else ""
    pw = [w for w in ws if w["text"].strip().replace(",", "") == tk] if tk else []
    anchor = pw[0] if pw else None
    src = "价格"
    if anchor is None:
        nm = [w for w in ws if (r["name"] or "")[:4] and (r["name"] or "")[:4] in w["text"]]
        anchor = nm[0] if nm else None; src = "名称"
    if anchor is None:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 行带="", 判定="未定位")); continue
    yc = (anchor["y0"] + anchor["y1"]) / 2
    above = [y for y in hy if y <= yc]; below = [y for y in hy if y >= yc]
    if not above or not below:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 行带="", 判定="无行线")); continue
    y0, y1 = max(above), min(below)
    cell = [w for w in ws if w["x0"] >= left - 2 and w["x1"] <= right + 2 and w["y0"] >= y0 - 1 and w["y1"] <= y1 + 1]
    toks = [w["text"].strip() for w in cell if w["text"].strip() in TOK]
    base = len({round((w["y0"] + w["y1"]) / 2 / 4) for w in cell})
    if len(toks) == 1 and base <= 1 and unit_ok(toks[0])[0]:
        v, got = "候选", toks[0]
    elif len(toks) > 1 or base > 1:
        v, got = "歧义", "|".join(toks)
    else:
        v, got = "无单位词", ""
    recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到=got,
                     行带="%.1f-%.1f" % (y0, y1), 判定=v, 锚点=src))

with open(os.path.join(GATE, "p5a3.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(recs[0].keys())); w.writeheader(); w.writerows(recs)
print("三页 %d 行｜%s" % (len(recs), dict(Counter(x["判定"] for x in recs))))
print("按页：", dict(Counter((x["页"], x["判定"]) for x in recs)))

cand = [x for x in recs if x["判定"] == "候选"]
pick = cand[:10]
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 18)
except Exception:
    font = ImageFont.load_default()
sheets = []
for x in pick:
    y0, y1 = [float(t) for t in x["行带"].split("-")]
    pg = doc[x["页"] - 1]
    pix = pg.get_pixmap(matrix=fitz.Matrix(S, S))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    band = img.crop((0, max(0, int(y0 * S) - 3), img.width, min(img.height, int(y1 * S) + 3)))
    lab = "%s p%s %-18s 价%-8s 取到 %-4r (%s锚)" % (x["id"], x["页"], x["名称"][:18], x["价格"], x["取到"], x["锚点"])
    sheets.append((lab, band))
W = 1560
sheet = Image.new("RGB", (W, sum(26 + b.height for _, b in sheets)), "white")
d = ImageDraw.Draw(sheet); yy = 0
for lab, b in sheets:
    d.text((6, yy + 2), lab, fill="black", font=font); yy += 26
    sheet.paste(b.crop((0, 0, min(W, b.width), b.height)), (0, yy)); yy += b.height
p_out = os.path.join(OUT, "sheet.png"); sheet.save(p_out)
print("-> %s（%dx%d，%d 条）" % (p_out, sheet.width, sheet.height, len(pick)))
doc.close()
