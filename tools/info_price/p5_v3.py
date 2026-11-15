# -*- coding: utf-8 -*-
"""P5 取词 v3：锚点基线判同一行 + 「同行价格格存在」（不论可否解析）。
输出 _gate\p5_v3.csv，并抽 10 行按行线裁图拼图 _gate\_p5v3\sheet.png。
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
OUT = os.path.join(GATE, "_p5v3")
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
S = 2155.0 / 842.0
os.makedirs(OUT, exist_ok=True)
UNIT_TOKENS = {"t", "kg", "m", "m2", "m3", "l", "个", "套", "块", "千块", "张", "根", "樘",
               "吨", "米", "立方米", "平方米", "千克", "公斤", "株", "芽", "丛", "节", "支",
               "箱", "棵", "束", "盆", "袋", "包", "筒", "盘", "捆", "副", "对", "片", "座",
               "kwh", "kw/h", "度", "月", "次", "项", "天", "m²", "m³"}

words = defaultdict(list)
with open(J, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        words[d["page"]].append(dict(x0=d["x0"] / S, x1=d["x1"] / S, y0=d["y0"] / S,
                                     y1=d["y1"] / S, text=d["text"], score=d.get("score", 0)))
doc = fitz.open(PDF)
grid = {}
for p in sorted(words):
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
rows = [dict(r) for r in con.execute("""select id,page,name,ifnull(spec,'') spec,price,ifnull(unit,'') unit,
        hard_error from info_price where issue='2021-06' and usable=0 and ifnull(hard_error,'')<>''""")]
con.close()

recs, okn, amb, non = [], 0, 0, 0
for r in rows:
    p = r["page"]
    if p not in words or p not in grid:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 行带="", 判定="无OCR/无网格")); non += 1; continue
    hy, vx = grid[p]; ws = words[p]
    uh = [w for w in ws if w["text"].strip() == "单位"]
    if not uh:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 行带="", 判定="无单位列表头")); non += 1; continue
    uc = (uh[0]["x0"] + uh[0]["x1"]) / 2
    left = max([x for x in vx if x < uc], default=uc - 40)
    right = min([x for x in vx if x > uc], default=uc + 40)
    key = (r["name"] or "")[:4]
    nm = [w for w in ws if key and key in w["text"]]
    if not nm:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 行带="", 判定="名称未定位")); non += 1; continue
    a = nm[0]; yc = (a["y0"] + a["y1"]) / 2
    above = [y for y in hy if y <= yc]; below = [y for y in hy if y >= yc]
    if not above or not below:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 行带="", 判定="无行线")); non += 1; continue
    y0, y1 = max(above), min(below)
    band = [w for w in ws if w["y0"] >= y0 - 1 and w["y1"] <= y1 + 1]
    # 条件 A：同行价格格存在（右侧任何含数字串的块，不要求可解析）
    has_price = any(w["x0"] > right and any(ch.isdigit() for ch in w["text"]) for w in band)
    if not has_price:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 行带="%.1f-%.1f" % (y0, y1),
                         判定="同行无价格格")); non += 1; continue
    # 条件 B：单位词必须与锚点同一基线（±4pt）且在本列本行格内
    cell = [w for w in band if w["x0"] >= left - 2 and w["x1"] <= right + 2
            and abs((w["y0"] + w["y1"]) / 2 - yc) <= 4]
    toks = [w["text"].strip() for w in cell if w["text"].strip() in UNIT_TOKENS]
    if len(toks) == 1 and unit_ok(toks[0])[0]:
        got = toks[0]; v = "候选"; okn += 1
    elif len(toks) > 1:
        got = "|".join(toks); v = "歧义(多单位词)"; amb += 1
    else:
        got = ""; v = "带内无单位词"; non += 1
    recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到=got,
                     行带="%.1f-%.1f" % (y0, y1), 判定=v))

with open(os.path.join(GATE, "p5_v3.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(recs[0].keys())); w.writeheader(); w.writerows(recs)
print("目标 %d｜候选 %d｜仍歧义 %d｜无单位词/未定位 %d" % (len(rows), okn, amb, non))
print("判定分布：", dict(Counter(x["判定"] for x in recs)))

# 抽 10 条候选裁图（按行线 y 直接裁，2.56px/pt）
cand = [x for x in recs if x["判定"] == "候选"]
pick = cand[:: max(1, len(cand) // 10)][:10]
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 18)
except Exception:
    font = ImageFont.load_default()
sheets = []
for x in pick:
    y0, y1 = [float(t) for t in x["行带"].split("-")]
    pg = doc[int(x["页"]) - 1]
    pix = pg.get_pixmap(matrix=fitz.Matrix(S, S))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    band = img.crop((0, max(0, int(y0 * S) - 3), img.width, min(img.height, int(y1 * S) + 3)))
    lab = "%s p%s %-16s 价%-8s 取到 %-4r" % (x["id"], x["页"], x["名称"][:16], x["价格"], x["取到"])
    sheets.append((lab, band))
W = 1560
sheet = Image.new("RGB", (W, sum(26 + b.height for _, b in sheets)), "white")
d = ImageDraw.Draw(sheet)
yy = 0
for lab, b in sheets:
    d.text((6, yy + 2), lab, fill="black", font=font); yy += 26
    sheet.paste(b.crop((0, 0, min(W, b.width), b.height)), (0, yy)); yy += b.height
p_out = os.path.join(OUT, "sheet.png")
sheet.save(p_out)
print("-> %s (%dx%d)｜%d 条" % (p_out, sheet.width, sheet.height, len(pick)))
doc.close()
