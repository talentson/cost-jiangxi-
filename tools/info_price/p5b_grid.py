# -*- coding: utf-8 -*-
"""P5-b：矢量线格抽取（单页 p123 端到端）。
1) get_drawings() 取横竖线 → 网格 cell（pt 精确边界）
2) cell 内文本：优先 PDF 文本层；无文本层的页用 OCR 块按「中心落在 cell 内」归属（只补字，不定行）
3) 行 = 相邻横线之间的 cell 组；单位列 = 表头含「单位」的列
产物：_gate\P5-b_p123线格抽取.csv、_gate\_p5b\row_XX.png
"""
import csv, json, os, sys
from collections import defaultdict, Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
import fitz
from PIL import Image

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUT = os.path.join(GATE, "_p5b")
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
S = 2155.0 / 842.0
PAGE = 123
os.makedirs(OUT, exist_ok=True)

doc = fitz.open(PDF)
pg = doc[PAGE - 1]
print("p%d：文本层词数 %d｜矢量图形 %d" % (PAGE, len(pg.get_text("words")), len(pg.get_drawings())))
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
HY, VX = m(hy), m(vx)
print("横线 %d 条、竖线 %d 条" % (len(HY), len(VX)))

# 词：文本层优先，缺则 OCR
words = []
tl = pg.get_text("words")
def cjk_ratio(ws):
    if not ws:
        return 0.0
    s = "".join(str(w[4]) for w in ws)
    n = sum(1 for ch in s if "\u4e00" <= ch <= "\u9fa5")
    return n / max(1, len(s))
if tl and cjk_ratio(tl) >= 0.3:
    for x0, y0, x1, y1, t, *_ in tl:
        words.append(dict(x0=x0, y0=y0, x1=x1, y1=y1, text=t, src="pdf"))
    print("文本层可用（CJK 占比 %.2f）" % cjk_ratio(tl))
else:
    print("文本层乱码（CJK 占比 %.2f）→ 用 OCR 补字，网格仍取矢量线" % cjk_ratio(tl))
    with open(J, encoding="utf-8") as fh:
        for line in fh:
            d = json.loads(line)
            if d["page"] == PAGE:
                words.append(dict(x0=d["x0"] / S, y0=d["y0"] / S, x1=d["x1"] / S, y1=d["y1"] / S,
                                  text=d["text"], src="ocr"))
print("词来源：%s，共 %d" % (Counter(w["src"] for w in words), len(words)))


def col_of(x):
    for i in range(len(VX) - 1):
        if VX[i] - 2 <= x <= VX[i + 1] + 2:
            return i
    return None


def row_of(y):
    for i in range(len(HY) - 1):
        if HY[i] - 2 <= y <= HY[i + 1] + 2:
            return i
    return None


grid = defaultdict(list)
for w in words:
    cx, cy = (w["x0"] + w["x1"]) / 2, (w["y0"] + w["y1"]) / 2
    r, c = row_of(cy), col_of(cx)
    if r is not None and c is not None:
        grid[(r, c)].append(w)
ncol = len(VX) - 1
# 表头：找到含「单位」的 (r,c)
uh = [(r, c) for (r, c), ws in grid.items() if any(w["text"].strip() == "单位" for w in ws)]
print("含『单位』的格：%s" % uh[:4])
hdr_r = min(r for r, _ in uh) if uh else None
unit_c = [c for r, c in uh if r == hdr_r]
print("表头行 r=%s，单位列 c=%s，网格 %d 行 × %d 列" % (hdr_r, unit_c, len(HY) - 1, ncol))
if uh and hdr_r is not None:
    hdr = []
    for c in range(ncol):
        txt = "".join(w["text"] for w in sorted(grid.get((hdr_r, c), []), key=lambda w: w["x0"]))
        hdr.append(txt)
    print("表头：%s" % hdr)

rowsout = []
for r in range(len(HY) - 1):
    cells = ["".join(w["text"] for w in sorted(grid.get((r, c), []), key=lambda w: w["x0"]))
             for c in range(ncol)]
    if not any(cells):
        continue
    rowsout.append(dict(行=r, y0=HY[r], y1=HY[r + 1], 高=round(HY[r + 1] - HY[r], 1),
                        单位=(cells[unit_c[0]] if unit_c else ""), 格=cells))
print("\n行数 %d；样例 3 行：" % len(rowsout))
for x in rowsout[:3]:
    print("   r%-3d h%-5s 单位=%-5r %s" % (x["行"], x["高"], x["单位"], [c[:12] for c in x["格"]][:9]))

with open(os.path.join(GATE, "P5-b_p123_grid_raw.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["行", "y0", "y1", "行高"] + ["列%d" % i for i in range(ncol)])
    for x in rowsout:
        w.writerow([x["行"], x["y0"], x["y1"], x["高"]] + x["格"])

# 裁 5 行
for k, x in enumerate([y for y in rowsout if y["单位"].strip()][:5], 1):
    pix = pg.get_pixmap(matrix=fitz.Matrix(S, S))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    band = img.crop((0, max(0, int(x["y0"] * S) - 2), img.width, min(img.height, int(x["y1"] * S) + 2)))
    band.save(os.path.join(OUT, "row_%02d.png" % k))
print("-> _gate/P5-b_p123线格抽取.csv；裁图 _gate/_p5b/row_01..05.png")
doc.close()
