# -*- coding: utf-8 -*-
"""城市归属清单：对几何判定为 L3/L4 的页，只裁页面上部 12% 送 rapidocr 取标题。
不回填任何数值字段。产物：_gate\\城市归属清单.csv + _gate\\城市归属清单_汇总.md
"""
import csv, json, os, sys
from collections import Counter, defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.path.insert(0, r"D:\dsh\_py_ocr")
sys.stdout.reconfigure(encoding="utf-8")
import fitz

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
REPAIR = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair"
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
TMP = r"D:\dsh\计价软件\_tmp\title_crop"
S = 2155.0 / 842.0
os.makedirs(TMP, exist_ok=True)
CITY = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]
import re
CNTY = re.compile(r"[\u4e00-\u9fa5]{2,4}(?:县|区)")

PDFI = {}
for dp, _, fs in os.walk(ROOT):
    for f in fs:
        if f.lower().endswith(".pdf"):
            PDFI.setdefault(f, os.path.join(dp, f))

import sqlite3
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select issue,page,count(*) n from info_price
        where issue like '2021%' group by issue,page""")]
src = dict(con.execute("""select issue,min(src_pdf) from info_price where issue like '2021%' group by issue""").fetchall())
con.close()

def blocks(issue):
    ym = issue.replace("-", "")[:6]
    out = defaultdict(list)
    p1 = os.path.join(BLK, "upright_%s.jsonl" % ym)
    if os.path.exists(p1):
        for line in open(p1, encoding="utf-8"):
            d = json.loads(line); out[d["page"]].append(d)
    if os.path.isdir(REPAIR):
        for f in os.listdir(REPAIR):
            if f.endswith(".ocr.jsonl") and ym[2:6] in f:
                for line in open(os.path.join(REPAIR, f), encoding="utf-8"):
                    d = json.loads(line); out[d["page"]].append(d)
    return out

# 几何判 L3：表头行含 ≥2 县区词（用已有 blocks）；L4：标题区含「新增」且「地材」（用 blocks 顶部词）
cand = []
CACHE = {}
for issue in sorted({r["issue"] for r in rows}):
    bl = CACHE.setdefault(issue, blocks(issue))
    for r in rows:
        if r["issue"] != issue:
            continue
        p = r["page"]; ws = bl.get(p)
        if not ws:
            continue
        ymin = min(w["y0"] for w in ws)
        top = [w["text"] for w in ws if w["y0"] < ymin + 150]
        joined = "".join(top)
        cnty = sorted(set(CNTY.findall(joined)))
        if len(cnty) >= 2:
            cand.append((issue, p, "L3", r["n"]))
        elif "新增" in joined and ("地材" in joined or "参考价" in joined):
            cand.append((issue, p, "L4", r["n"]))
print("几何/块判定的 L3+L4 页：%d" % len(cand))

from rapidocr_onnxruntime import RapidOCR
ocr = RapidOCR()
out, fails = [], []
for issue, p, kind, n in cand:
    pdf = PDFI.get(src.get(issue, ""))
    if not pdf:
        fails.append((issue, p, kind, "无PDF")); continue
    doc = fitz.open(pdf)
    if not (1 <= p <= doc.page_count):
        doc.close(); fails.append((issue, p, kind, "页号越界")); continue
    pg = doc[p - 1]
    h = pg.rect.height
    # 标题区 = 表头行（含「序号/材料名称」）以上；取 OCR 块里表头词的最小 y
    ws0 = bl.get(p, [])
    hdr_y = [w["y0"] / S for w in ws0 if w["text"].strip() in ("序号", "材料名称", "型号及规格")]
    if hdr_y:
        top = min(hdr_y)
    else:
        hy = []
        for dd in pg.get_drawings():
            for it in dd["items"]:
                if it[0] == "l" and abs(it[1].y - it[2].y) < 0.6 and abs(it[1].x - it[2].x) > 15:
                    hy.append(round(min(it[1].y, it[2].y), 1))
                elif it[0] == "re" and it[1].height < 2:
                    hy.append(round(it[1].y0, 1))
        top = min([y for y in hy if y > 20], default=h * 0.08)
    clip = fitz.Rect(0, 0, pg.rect.width, max(28.0, top - 2))
    fp = os.path.join(TMP, "%s_p%03d.png" % (issue.replace("-", ""), p))
    pg.get_pixmap(matrix=fitz.Matrix(300 / 72.0, 300 / 72.0), clip=clip).save(fp)
    doc.close()
    try:
        res, _ = ocr(fp)
        title = "".join(x[1] for x in res) if res else ""
    except Exception as e:
        fails.append((issue, p, kind, "OCR失败 %s" % e)); continue
    city = [c for c in CITY if c + "市" in title or c in title]
    cnty = sorted(set(CNTY.findall(title)))
    if len(cnty) >= 2:
        judge, cityv = "L3分县市", ("/".join(cnty[:3]))
    elif city:
        judge, cityv = "某市表", city[0] + "市"
    else:
        judge, cityv = "保留全省", ""
    out.append(dict(期次=issue, 页=p, 块判=kind, 标题=title[:60], 判定=judge,
                    市或县=cityv, 行数=n))

with open(os.path.join(GATE, "城市归属清单.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["期次", "页", "块判", "标题", "判定", "市或县", "行数"])
    w.writeheader(); w.writerows(out)
with open(os.path.join(GATE, "城市归属_待目检.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh); w.writerow(["期次", "页", "块判", "原因"]); w.writerows(fails)

agg = Counter(x["判定"] for x in out)
rowsagg = {k: sum(x["行数"] for x in out if x["判定"] == k) for k in agg}
cityc = Counter(x["市或县"] for x in out if x["判定"] == "某市表")
md = ["# 城市归属清单（标题带 OCR，2026-11-12）", "",
      "只裁页面上部 12% 送 rapidocr 取标题，不回填任何数值字段。", "",
      "| 判定 | 页数 | 行数 |", "|---|---|---|"]
for k in agg:
    md.append("| %s | %d | %d |" % (k, agg[k], rowsagg[k]))
md += ["", "标题含某市的页（按市聚合）：", "", "| 市 | 页数 |", "|---|---|"]
for c, n in cityc.most_common():
    md.append("| %s | %d |" % (c, n))
md += ["", "识别失败/待目检：%d 页（清单 `城市归属_待目检.csv`）" % len(fails)]
open(os.path.join(GATE, "城市归属清单_汇总.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("判定分布：", dict(agg), "｜行数：", rowsagg)
print("失败 %d 页" % len(fails))
print("-> _gate/城市归属清单.csv、城市归属清单_汇总.md、城市归属_待目检.csv")


