# -*- coding: utf-8 -*-
"""L3/L4 列名城市映射：用线格取表头 cell 文本，从列名抽县区词与价格列数（只读）。

输出：_gate\L3L4_列名城市映射.csv、_gate\L3L4_列名城市映射.md
"""
import csv, json, os, re, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import fitz, sqlite3

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
REPAIR = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair"
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
S = 2155.0 / 842.0
CITY11 = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]
CNTY = re.compile(r"^[\u4e00-\u9fa5]{2,5}(?:县|区|市)$")

PDFI = {}
for dp, _, fs in os.walk(ROOT):
    for f in fs:
        if f.lower().endswith(".pdf"):
            PDFI.setdefault(f, os.path.join(dp, f))

def blocks(issue):
    ym = issue.replace("-", "")[:6]
    out = defaultdict(list)
    p1 = os.path.join(BLK, "upright_%s.jsonl" % ym)
    if os.path.exists(p1):
        for line in open(p1, encoding="utf-8"):
            d = json.loads(line)
            out[d["page"]].append(dict(x0=d["x0"]/S, x1=d["x1"]/S, y0=d["y0"]/S, y1=d["y1"]/S, t=d["text"]))
    if os.path.isdir(REPAIR):
        for f in os.listdir(REPAIR):
            if f.endswith(".ocr.jsonl") and ym[2:6] in f:
                for line in open(os.path.join(REPAIR, f), encoding="utf-8"):
                    d = json.loads(line)
                    out[d["page"]].append(dict(x0=d["x0"]/S, x1=d["x1"]/S, y0=d["y0"]/S, y1=d["y1"]/S, t=d["text"]))
    return out

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select issue,page,src_pdf,count(*) n,
        sum(case when trim(city)='全省' then 1 else 0 end) prov from info_price
        where issue like '2021%' group by issue,page having prov>0""")]
con.close()
print("含『全省』行的页：%d" % len(rows))

out, reasons = [], Counter()
for r in rows:
    issue, page = r["issue"], r["page"]
    bl = blocks(issue)
    ws = bl.get(page) or []
    pdf = PDFI.get(r["src_pdf"])
    if not pdf:
        out.append(dict(期次=issue, 页=page, 表头列名="", 县区词="", 县区列数=0, 价格列数=0,
                        判定="UNKNOWN", 行数=r["n"], 全省行=r["prov"], 原因="无 PDF"))
        reasons["无PDF"] += 1
        continue
    doc = fitz.open(pdf)
    pg = doc[page - 1]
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
    doc.close()
    m = lambda v: [x for i, x in enumerate(sorted(v)) if i == 0 or x - sorted(v)[i-1] > 1.2]
    HY, VX = m(hy), m(vx)
    if not ws:
        out.append(dict(期次=issue, 页=page, 表头列名="", 县区词="", 县区列数=0, 价格列数=0,
                        判定="UNKNOWN", 行数=r["n"], 全省行=r["prov"], 原因="无 OCR 词流（该页未识别）"))
        reasons["无OCR词流"] += 1
        continue
    if len(HY) < 3 or len(VX) < 3:
        out.append(dict(期次=issue, 页=page, 表头列名="", 县区词="", 县区列数=0, 价格列数=0,
                        判定="UNKNOWN", 行数=r["n"], 全省行=r["prov"], 原因="无矢量线格（%d×%d）" % (len(HY)-1, len(VX)-1)))
        reasons["无矢量线格"] += 1
        continue
    # 取前两行作表头
    hdr_cells = []
    for ri in range(min(2, len(HY) - 1)):
        cells = []
        for ci in range(len(VX) - 1):
            txt = "".join(sorted([w["t"] for w in ws
                                  if VX[ci]-2 <= (w["x0"]+w["x1"])/2 <= VX[ci+1]+2
                                  and HY[ri]-1 <= w["y0"] < HY[ri+1]-1], key=lambda t: t))
            cells.append(txt)
        hdr_cells.append(cells)
    flat = hdr_cells[0] if any(hdr_cells) else []
    if not any(flat) and len(hdr_cells) > 1:
        flat = hdr_cells[1]
    names = [c.strip() for c in flat]
    vert = sum(1 for w in ws if (w["y1"]-w["y0"]) > 2.2*max(1e-6, (w["x1"]-w["x0"])))
    cty = [n for n in names if CNTY.match(n) and not any(c in n for c in CITY11)]
    price_cols = [n for n in names if n and (("参考价" in n) or ("价格" in n))]
    has_note = any("备注" in n for n in names)
    if len(cty) >= 2:
        verdict = "L3县市表"
    elif has_note and not cty:
        verdict = "L4某某表(带备注)"
    elif "性能" in "".join(names):
        verdict = "L5专刊表"
    elif any(names):
        verdict = "全省表"
    else:
        verdict = "UNKNOWN"
    reason = ""
    if verdict == "UNKNOWN":
        reason = "表头为空（竖排词 %d 个）" % vert if vert else "表头为空"
        reasons[reason] += 1
    out.append(dict(期次=issue, 页=page, 表头列名="|".join([n for n in names if n]),
                    县区词="、".join(cty), 县区列数=len(cty),
                    价格列数=max(1, len(price_cols)) if price_cols else (len(cty) or 1),
                    判定=verdict, 行数=r["n"], 全省行=r["prov"], 原因=reason))

with open(os.path.join(GATE, "L3L4_列名城市映射.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
agg = Counter(x["判定"] for x in out)
rows_agg = {k: sum(x["行数"] for x in out if x["判定"] == k) for k in agg}
prov_agg = {k: sum(x["全省行"] for x in out if x["判定"] == k) for k in agg}
print("判定分布（页）：", dict(agg))
print("对应行数：", rows_agg)
print("对应全省行：", prov_agg)
print("UNKNOWN 原因：", dict(reasons))
md = ["# L3/L4 列名城市映射（只读，2026-11-12）", "",
      "方法：对含 `全省` 行的 2021 页，用矢量线格取**表头行 cell 文本**，从列名抽县区词（`XX县/XX区/XX市`，排除 11 设区市）与价格列数；不碰页眉 OCR。", "",
      "| 判定 | 页数 | 行数 | 全省行 |", "|---|---|---|---|"]
for k in agg:
    md.append("| %s | %d | %d | %d |" % (k, agg[k], rows_agg[k], prov_agg[k]))
md += ["", "合计 %d 页 / %d 行 / 全省 %d 行。" % (len(out), sum(x["行数"] for x in out), sum(x["全省行"] for x in out)), ""]
if reasons:
    md += ["## 取不到县区词的页（原因）", ""]
    for k, v in reasons.most_common():
        md.append("- %s：%d 页" % (k, v))
md += ["", "明细见 `L3L4_列名城市映射.csv`（逐页：表头列名 / 县区词 / 县区列数 / 判定 / 行数 / 全省行 / 原因）。"]
open(os.path.join(GATE, "L3L4_列名城市映射.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("-> _gate/L3L4_列名城市映射.csv、.md")
