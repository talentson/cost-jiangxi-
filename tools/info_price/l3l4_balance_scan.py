# -*- coding: utf-8 -*-
"""补余额：扫 151 个『含全省行但不在候选集』的页特征（只读）。

对每页取：页宽高（是否横版）、矢量横线/竖线数、线格列数、是否有 OCR 词流。
输出 _gate\_l3l4\balance_pages.csv
"""
import csv, json, os, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import fitz

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
REPAIR = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair"
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
OUTD = os.path.join(GATE, "_l3l4")
os.makedirs(OUTD, exist_ok=True)

PDFI = {}
for dp, _, fs in os.walk(ROOT):
    for f in fs:
        if f.lower().endswith(".pdf"):
            PDFI.setdefault(f, os.path.join(dp, f))

con = sqlite3.connect(DB)
rows = [dict(zip(("issue", "page", "src_pdf", "n", "prov"), r)) for r in con.execute("""
    select issue,page,src_pdf,count(*),sum(case when trim(city)='全省' then 1 else 0 end)
    from info_price where issue like '2021%' group by issue,page having sum(case when trim(city)='全省' then 1 else 0 end)>0""")]
con.close()

v3k = {(r["期次"], r["页"]) for r in csv.DictReader(open(os.path.join(GATE, "L3L4_列名城市映射_v3.csv"), encoding="utf-8-sig"))}
rest = [r for r in rows if (r["issue"], str(r["page"])) not in v3k]
print("候选集外页 %d，全省行 %d，行合计 %d" % (len(rest), sum(r["prov"] for r in rest), sum(r["n"] for r in rest)))

# OCR 词流可用性
def has_ocr(issue):
    ym = issue.replace("-", "")[:6]
    if os.path.exists(os.path.join(BLK, "upright_%s.jsonl" % ym)):
        return True
    if os.path.isdir(REPAIR) and any(f.endswith(".ocr.jsonl") and ym[2:6] in f for f in os.listdir(REPAIR)):
        return True
    return False

out = []
for r in rest:
    pdf = PDFI.get(r["src_pdf"])
    rec = dict(期次=r["issue"], 页=r["page"], 行数=r["n"], 全省行=r["prov"],
               页宽=0, 页高=0, 横版="", 横线=0, 竖线=0, 列数=0, 有词流="", 特征="")
    if not pdf:
        rec["特征"] = "无PDF"
        out.append(rec); continue
    doc = fitz.open(pdf)
    pg = doc[r["page"] - 1]
    w, h = pg.rect.width, pg.rect.height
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
    cols = max(0, len(VX) - 1)
    occ = has_ocr(r["issue"])
    rec.update(页宽=round(w, 1), 页高=round(h, 1), 横版="是" if w > h else "否",
               横线=len(HY), 竖线=len(VX), 列数=cols, 有词流="是" if occ else "否")
    if len(HY) < 3 or len(VX) < 3:
        rec["特征"] = "无矢量线格"
    elif cols < 8:
        rec["特征"] = "线格<8列"
    else:
        rec["特征"] = "线格≥8列(未入候选)"
    if not occ:
        rec["特征"] += "+无词流"
    out.append(rec)

p = os.path.join(OUTD, "balance_pages.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)

print("\n== 特征分布（页 / 全省行 / 行合计）==")
agg = defaultdict(lambda: [0, 0, 0])
for r in out:
    a = agg[r["特征"]]; a[0] += 1; a[1] += r["全省行"]; a[2] += r["行数"]
for k, v in sorted(agg.items(), key=lambda kv: -kv[1][1]):
    print("  %-28s %3d 页  %5d 行  %5d 全省行" % (k, v[0], v[2], v[1]))
print("  %-28s %3d 页  %5d 行  %5d 全省行" % ("合计", sum(v[0] for v in agg.values()),
      sum(v[2] for v in agg.values()), sum(v[1] for v in agg.values())))
print("\n列数分布:", dict(sorted(Counter(r["列数"] for r in out).items())))
print("横版分布:", dict(Counter(r["横版"] for r in out)))
print("期次分布:", dict(sorted(Counter(r["期次"] for r in out).items())))
print("->", p)
