# -*- coding: utf-8 -*-
"""P5 v4：行框内必须同时含「价格串 + 名称前缀」；行框高 ≤ 主行距×1.3；报偏移残差。"""
import csv, json, os, statistics, sys
from collections import Counter, defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
import fitz
from PIL import Image, ImageDraw, ImageFont
from gate_units import unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUT = os.path.join(GATE, "_p5v4")
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
S = 2155.0 / 842.0
os.makedirs(OUT, exist_ok=True)
TOK = {"t", "kg", "m", "m2", "m3", "l", "个", "套", "块", "千块", "张", "根", "樘", "吨", "米",
       "立方米", "平方米", "千克", "公斤", "株", "芽", "丛", "节", "支", "箱", "棵", "束", "盆",
       "袋", "包", "筒", "盘", "捆", "副", "对", "片", "座", "kwh", "度", "月", "次", "项", "天",
       "m²", "m³"}

words = defaultdict(list)
with open(J, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        words[d["page"]].append(dict(x0=d["x0"] / S, x1=d["x1"] / S, y0=d["y0"] / S,
                                     y1=d["y1"] / S, text=d["text"]))

doc = fitz.open(PDF)
geom = {}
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
    m = lambda v, tol=1.2: [x for i, x in enumerate(sorted(v)) if i == 0 or x - sorted(v)[i - 1] > tol]
    hyy, vxx = m(hy), m(vx)
    gaps = [round(b - a, 1) for a, b in zip(hyy, hyy[1:]) if 6 <= b - a <= 60]
    pitch = Counter(gaps).most_common(1)[0][0] if gaps else 18.0
    geom[p] = dict(hy=hyy, vx=vxx, pitch=pitch)
print("页面主行距：", {p: geom[p]["pitch"] for p in sorted(geom)[:10]})

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select id,page,seq,name,ifnull(spec,'') spec,price,ifnull(unit,'') unit,
        hard_error from info_price where issue='2021-06' and usable=0 and ifnull(hard_error,'')<>''""" )]
con.close()

recs, offs = [], []
for r in rows:
    p = r["page"]
    if p not in words or p not in geom:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 行带="", 锚点="无", 判定="无OCR/无几何"))
        continue
    g = geom[p]; ws = words[p]
    uh = [w for w in ws if w["text"].strip() == "单位"]
    if not uh:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 行带="", 锚点="无", 判定="无单位表头"))
        continue
    uc = (uh[0]["x0"] + uh[0]["x1"]) / 2
    left = max([x for x in g["vx"] if x < uc], default=uc - 40)
    right = min([x for x in g["vx"] if x > uc], default=uc + 40)
    tk = ("%g" % float(r["price"])) if r["price"] else ""
    pw = [w for w in ws if tk and w["text"].strip().replace(",", "") == tk]
    key = (r["name"] or "")[:4]
    nm = [w for w in ws if key and key in w["text"]]
    anchor_kind = "价格" if pw else ("序号" if str(r["seq"] or "").strip().isdigit() else "无")
    if not pw:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 行带="", 锚点=anchor_kind, 判定="未定位"))
        continue
    boxes = []
    for w in pw:
        yc = (w["y0"] + w["y1"]) / 2
        above = [y for y in g["hy"] if y <= yc]; below = [y for y in g["hy"] if y >= yc]
        if not above or not below:
            continue
        y0, y1 = max(above), min(below)
        if (y1 - y0) > g["pitch"] * 1.3:
            continue                       # 跨两行 → 丢弃
        inband = [x for x in ws if x["y0"] >= y0 - 1 and x["y1"] <= y1 + 1]
        if not nm or not any(n["y0"] >= y0 - 1 and n["y1"] <= y1 + 1 for n in nm):
            continue                       # 行框内无名称前缀 → 不算命中
        boxes.append((y0, y1, yc))
    if not boxes:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 行带="", 锚点=anchor_kind, 判定="AMBIGUOUS(行框不含名称或过高)"))
        continue
    uniq = {(round(b[0], 1), round(b[1], 1)) for b in boxes}
    if len(uniq) > 1:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 行带="", 锚点=anchor_kind, 判定="AMBIGUOUS(多行框)"))
        continue
    y0, y1, yc = boxes[0]
    offs.append(yc - (y0 + y1) / 2)
    cell = [x for x in ws if x["x0"] >= left - 2 and x["x1"] <= right + 2 and x["y0"] >= y0 - 1 and x["y1"] <= y1 + 1]
    toks = [x["text"].strip() for x in cell if x["text"].strip() in TOK]
    if len(toks) == 1 and unit_ok(toks[0])[0]:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到=toks[0],
                         行带="%.1f-%.1f" % (y0, y1), 锚点="价格", 判定="命中"))
    elif toks:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="|".join(toks),
                         行带="%.1f-%.1f" % (y0, y1), 锚点="价格", 判定="AMBIGUOUS(多单位词)"))
    else:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="",
                         行带="%.1f-%.1f" % (y0, y1), 锚点="价格", 判定="无单位词"))

with open(os.path.join(GATE, "p5v4.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(recs[0].keys())); w.writeheader(); w.writerows(recs)
cnt = Counter(x["判定"] for x in recs)
hit = cnt.get("命中", 0)
print("\n目标 %d｜命中 %d｜AMBIGUOUS %d｜无单位词 %d｜未定位 %d｜其他 %d"
      % (len(recs), hit, sum(v for k, v in cnt.items() if k.startswith("AMBIGUOUS")),
         cnt.get("无单位词", 0), cnt.get("未定位", 0),
         sum(v for k, v in cnt.items() if k in ("无OCR/无几何", "无单位表头"))))
print("判定分布：", dict(cnt))
if offs:
    med = statistics.median([abs(o) for o in offs])
    print("偏移残差：中位 %.2fpt｜样本 %d" % (med, len(offs)))
else:
    print("偏移残差：无样本")

pick = [x for x in recs if x["判定"] == "命中"][:10]
if pick:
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
        sheets.append(("%s p%s %-18s 价%-8s 取到 %-4r" % (x["id"], x["页"], x["名称"][:18], x["价格"], x["取到"]), band))
    W = 1560
    sheet = Image.new("RGB", (W, sum(26 + b.height for _, b in sheets)), "white")
    d = ImageDraw.Draw(sheet); yy = 0
    for lab, b in sheets:
        d.text((6, yy + 2), lab, fill="black", font=font); yy += 26
        sheet.paste(b.crop((0, 0, min(W, b.width), b.height)), (0, yy)); yy += b.height
    p_out = os.path.join(OUT, "sheet.png"); sheet.save(p_out)
    print("-> %s（%d 条）" % (p_out, len(pick)))
doc.close()
