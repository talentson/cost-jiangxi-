# -*- coding: utf-8 -*-
"""对 151 个 7 列页取表头 cell 文本，按 v3 同一判据判档（只读）。

复用 colmap.py 的线格 + 词流归属方法，判据与 l3l4_v3.py 完全一致：
E1/E2 县区证据 ≥2 → L3；<2 且含备注 → L4；=0 且无备注 → 全省表；表头空 → UNKNOWN。
输出 _gate\_l3l4\balance_7col_header.csv + 汇总打印。
"""
import csv, json, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import fitz

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
REPAIR = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair"
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
OUTD = os.path.join(GATE, "_l3l4")
S = 2155.0 / 842.0
CITY11 = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]
RE_E1 = re.compile(r"[\u4e00-\u9fa5]{2,4}(?:县|区)")
RE_E2 = re.compile(r"([\u4e00-\u9fa5]{2,4}(?:县|区))\s*\d")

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

rows = list(csv.DictReader(open(os.path.join(OUTD, "balance_pages.csv"), encoding="utf-8-sig")))
con = sqlite3.connect(DB)
srcmap = {(i, str(p)): s for i, p, s in con.execute("select issue,page,src_pdf from info_price group by issue,page")}
con.close()

out = []
for r in rows:
    issue, page = r["期次"], int(r["页"])
    ws = blocks(issue).get(page) or []
    pdf = PDFI.get(srcmap.get((issue, str(page)), ""))
    rec = dict(期次=issue, 页=page, 行数=r["行数"], 全省行=r["全省行"], 列数=r["列数"],
               表头列名="", 县区证据="", 含备注="", 判定="UNKNOWN", 原因="")
    if not pdf:
        rec["原因"] = "无PDF"; out.append(rec); continue
    doc = fitz.open(pdf); pg = doc[page - 1]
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
    def dedup(v):
        s = sorted(v); return [x for i, x in enumerate(s) if i == 0 or x - s[i-1] > 1.2]
    HY, VX = dedup(hy), dedup(vx)
    hdr = []
    for ri in range(min(2, len(HY) - 1)):
        cells = []
        for ci in range(len(VX) - 1):
            txt = "".join(sorted([w["t"] for w in ws
                                  if VX[ci]-2 <= (w["x0"]+w["x1"])/2 <= VX[ci+1]+2
                                  and HY[ri]-1 <= w["y0"] < HY[ri+1]-1], key=lambda t: t))
            cells.append(txt.strip())
        hdr.append(cells)
    flat = hdr[0] if any(hdr) else (hdr[1] if len(hdr) > 1 else [])
    ev = []
    for c in flat:
        for m in RE_E1.findall(c):
            if not any(ci in m for ci in CITY11) and m not in [e[0] for e in ev]: ev.append((m, "E1"))
        for m in RE_E2.findall(c):
            if not any(ci in m for ci in CITY11) and m not in [e[0] for e in ev]: ev.append((m, "E2"))
    has_note = any("备注" in c for c in flat)
    if not any(flat): v = "UNKNOWN"
    elif len(ev) >= 2: v = "L3县市表"
    elif has_note: v = "L4某某表(带备注)"
    else: v = "全省表"
    rec.update(表头列名="|".join([c for c in flat if c]), 县区证据="、".join(f"{n}({k})" for n, k in ev[:3]),
               含备注="是" if has_note else "否", 判定=v, 原因="" if v != "UNKNOWN" else "表头带无文本")
    out.append(rec)

p = os.path.join(OUTD, "balance_7col_header.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)

agg = defaultdict(lambda: [0, 0])
for r in out:
    a = agg[r["判定"]]; a[0] += 1; a[1] += int(r["全省行"])
print("== 151 个 7 列页判档（页 / 全省行）==")
for k, v in agg.items(): print("  %-18s %3d 页  %5d 全省行" % (k, v[0], v[1]))
print("\n表头样例（前 12 页）：")
for r in out[:12]:
    print("  %s p%-3s 列%s | %s → %s" % (r["期次"], r["页"], r["列数"], r["表头列名"][:60], r["判定"]))
print("\n表头去重计数：")
for k, v in Counter(r["表头列名"] for r in out).most_common(8):
    print("  %4d × %s" % (v, k[:70]))
print("->", p)
