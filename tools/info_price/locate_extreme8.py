# -*- coding: utf-8 -*-
"""回图核验 8 行极端错价（T/t 单价 <100 且 usable=1）。按名称+城市定位原行并裁图。"""
import os, sys, json
import pymupdf

sys.stdout.reconfigure(encoding="utf-8")
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\_ucheck85\extreme"
os.makedirs(OUT, exist_ok=True)

ROWS = [
    ("527592", "2024-03", 13, "钢轨", "新余"),
    ("533030", "2024-04", 13, "钢轨", "新余"),
    ("203218", "2021-08", 90, "盘螺", "铅山"),
    ("217858", "2021-10", 96, "螺纹钢", "万年"),
    ("188785", "2021-05", 96, "真石漆", None),
    ("188786", "2021-05", 96, "水包砂", None),
    ("211037", "2021-09", 124, "海螺水泥", None),
]
dirs = [d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d))]
res = []
for rid, key, pno, name, city in ROWS:
    cands = sorted([d for d in dirs if d.startswith(key)])
    if not cands:
        res.append(dict(id=rid, status="NO_DIR")); continue
    d = os.path.join(ROOT, cands[0])
    pdf = [f for f in os.listdir(d) if f.lower().endswith(".pdf")][0]
    doc = pymupdf.open(os.path.join(d, pdf))
    if pno > doc.page_count:
        res.append(dict(id=rid, status="PAGE_OOR", pc=doc.page_count)); doc.close(); continue
    page = doc[pno - 1]
    words = page.get_text("words")
    hits = [w for w in words if name[:3] in w[4]]
    if city:
        near = [w for w in words if city[:2] in w[4]]
    else:
        near = []
    full = os.path.join(OUT, f"{rid}_{key}_p{pno}_full.png")
    band = os.path.join(OUT, f"{rid}_{key}_p{pno}_band.png")
    if hits:
        w = hits[0]
        r = page.rect
        page.get_pixmap(dpi=220, clip=pymupdf.Rect(r.x0, max(r.y0, w[1] - 5), r.x1, min(r.y1, w[3] + 5))).save(band)
        res.append(dict(id=rid, key=key, page=pno, status="OK", y=round(w[1], 1), band=band, hits=len(hits)))
        print(f"[{rid}] {key} p{pno} 命中 y={w[1]:.0f} → band")
    else:
        page.get_pixmap(dpi=160).save(full)
        res.append(dict(id=rid, key=key, page=pno, status="NO_TEXT", full=full, words=len(words)))
        print(f"[{rid}] {key} p{pno} 无文本层（words={len(words)}）→ full")
    doc.close()

json.dump(res, open(os.path.join(OUT, "locate.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("done")
