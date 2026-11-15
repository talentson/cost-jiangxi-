# -*- coding: utf-8 -*-
"""L3/L4 列名映射 v2：对「≥8 列」的候选页，裁**表头带**（首两条横线之间）送 rapidocr，
按 x 归列得列名，再抽县区词。只读。

产物：_gate\L3L4_列名城市映射.csv / .md
"""
import csv, json, os, re, sys
from collections import Counter, defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.path.insert(0, r"D:\dsh\_py_ocr")
sys.stdout.reconfigure(encoding="utf-8")
import fitz, sqlite3
from rapidocr_onnxruntime import RapidOCR

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
TMP = r"D:\dsh\计价软件\_tmp\hdr"
os.makedirs(TMP, exist_ok=True)
CITY11 = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]
CNTY = re.compile(r"^[\u4e00-\u9fa5]{2,5}(?:县|区|市)$")
PDFI = {}
for dp, _, fs in os.walk(ROOT):
    for f in fs:
        if f.lower().endswith(".pdf"):
            PDFI.setdefault(f, os.path.join(dp, f))

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select issue,page,src_pdf,count(*) n,
        sum(case when trim(city)='全省' then 1 else 0 end) prov from info_price
        where issue like '2021%' group by issue,page having prov>0""")]
con.close()

def hlines(pg):
    hy, vx = set(), set()
    for d in pg.get_drawings():
        for it in d["items"]:
            if it[0] == "l":
                a, b = it[1], it[2]
                if abs(a.y - b.y) < 0.6 and abs(a.x - b.x) > 15: hy.add(round(a.y, 1))
                elif abs(a.x - b.x) < 0.6 and abs(a.y - b.y) > 6: vx.add(round(a.x, 1))
            elif it[0] == "re":
                rr = it[1]
                if rr.height < 2: hy.add(round(rr.y0, 1))
                if rr.width < 2: vx.add(round(rr.x0, 1))
    m = lambda v: [x for i, x in enumerate(sorted(v)) if i == 0 or x - sorted(v)[i-1] > 1.2]
    return m(hy), m(vx)

cand = []
for r in rows:
    pdf = PDFI.get(r["src_pdf"])
    if not pdf:
        continue
    doc = fitz.open(pdf); pg = doc[r["page"] - 1]
    HY, VX = hlines(pg)
    doc.close()
    if len(VX) - 1 >= 8:
        cand.append((r, len(VX) - 1, len(HY) - 1))
print("候选页（≥8 列）：%d / 含全省行页 %d" % (len(cand), len(rows)))

ocr = RapidOCR()
out = []
for r, ncol, nrow in cand:
    pdf = PDFI[r["src_pdf"]]
    doc = fitz.open(pdf); pg = doc[r["page"] - 1]
    HY, VX = hlines(pg)
    y0 = HY[0] if HY else 20
    y1 = HY[3] if len(HY) > 3 else (HY[1] if len(HY) > 1 else y0 + 40)
    clip = fitz.Rect(0, max(0, y0 - 2), pg.rect.width, min(pg.rect.height, y1 + 2))
    fp = os.path.join(TMP, "%s_%03d.png" % (r["issue"].replace("-", ""), r["page"]))
    pg.get_pixmap(matrix=fitz.Matrix(300/72.0, 300/72.0), clip=clip).save(fp)
    doc.close()
    try:
        res, _ = ocr(fp)
    except Exception:
        res = None
    names = [""] * (len(VX) - 1)
    if res:
        for box, txt, score in res:
            xs = [p[0] for p in box]; cx = sum(xs)/len(xs)
            ci = next((i for i in range(len(VX)-1) if VX[i]-2 <= cx/ (300/72.0) <= VX[i+1]+2), None)
            if ci is not None:
                names[ci] += txt
    names = [n.strip() for n in names]
    cty = []
    for n in names:
        for mm in re.findall(r"[\u4e00-\u9fa5]{2,4}(?:县|区)", n):
            if not any(c in mm for c in CITY11) and mm not in cty:
                cty.append(mm)
    if len(cty) >= 2:
        verdict = "L3县市表"
    elif any("备注" in n for n in names) and not cty:
        verdict = "L4某某表(带备注)"
    elif any("性能" in n for n in names):
        verdict = "L5专刊表"
    elif any(names):
        verdict = "全省表"
    else:
        verdict = "UNKNOWN"
    out.append(dict(期次=r["issue"], 页=r["page"], 列数=len(VX)-1, 行数=r["n"], 全省行=r["prov"],
                    表头列名="|".join([n for n in names if n]), 县区词="、".join(cty),
                    县区列数=len(cty), 判定=verdict,
                    原因="" if verdict != "UNKNOWN" else "表头带 OCR 空"))
    if len(out) % 25 == 0:
        print("  ...%d/%d" % (len(out), len(cand)))

with open(os.path.join(GATE, "L3L4_列名城市映射.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
agg = Counter(x["判定"] for x in out)
rows_agg = {k: sum(x["行数"] for x in out if x["判定"] == k) for k in agg}
prov_agg = {k: sum(x["全省行"] for x in out if x["判定"] == k) for k in agg}
print("判定：", dict(agg)); print("行数：", rows_agg); print("全省行：", prov_agg)
md = ["# L3/L4 列名城市映射（只读，2026-11-12）", "",
      "方法：对含 `全省` 行且线格 ≥8 列的页，裁**表头带**（首两条横线之间）送 rapidocr，按 x 归列成列名，抽县区词（`XX县/区/市`，排除 11 设区市）。", "",
      "| 判定 | 页数 | 行数 | 全省行 |", "|---|---|---|---|"]
for k in agg:
    md.append("| %s | %d | %d | %d |" % (k, agg[k], rows_agg[k], prov_agg[k]))
md += ["", "候选口径：含 `全省` 行的 2021 页共 %d 页，其中线格 ≥8 列 **%d 页**（窄表即主表/单列表，不属 L3/L4）。"
       % (len(rows), len(cand)), "",
       "明细见 `L3L4_列名城市映射.csv`（逐页：列数 / 表头列名 / 县区词 / 县区列数 / 判定 / 行数 / 全省行 / 原因）。"]
open(os.path.join(GATE, "L3L4_列名城市映射.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("-> _gate/L3L4_列名城市映射.csv、.md")


