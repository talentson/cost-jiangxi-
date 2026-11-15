# -*- coding: utf-8 -*-
"""p54 几何诊断：横线 y / 行高分布 / 跨行合并跨度 / 用线格重跑该页 P5 / 价格格实况。"""
import csv, json, os, sys
from collections import Counter, defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
import fitz
from gate_units import unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
S = 2155.0 / 842.0
PAGE = 54

doc = fitz.open(PDF)
pg = doc[PAGE - 1]
segs = []          # 横线：y, x0, x1
vsegs = []         # 竖线：x, y0, y1
for d in pg.get_drawings():
    for it in d["items"]:
        if it[0] == "l":
            a, b = it[1], it[2]
            if abs(a.y - b.y) < 0.6 and abs(a.x - b.x) > 15:
                segs.append((round(a.y, 1), round(min(a.x, b.x), 1), round(max(a.x, b.x), 1)))
            elif abs(a.x - b.x) < 0.6 and abs(a.y - b.y) > 6:
                vsegs.append((round(a.x, 1), round(min(a.y, b.y), 1), round(max(a.y, b.y), 1)))
        elif it[0] == "re":
            r = it[1]
            if r.height < 2:
                segs.append((round(r.y0, 1), round(r.x0, 1), round(r.x1, 1)))
            if r.width < 2:
                vsegs.append((round(r.x0, 1), round(r.y0, 1), round(r.y1, 1)))

HY = sorted({s[0] for s in segs})
heights = [round(b - a, 1) for a, b in zip(HY, HY[1:])]
print("p54：横线段 %d（去重后 y %d 个）、竖线 %d" % (len(segs), len(HY), len(vsegs)))
print("行高分布：", Counter(heights).most_common(6))
pitch = Counter([h for h in heights if h > 6]).most_common(1)[0][0]
print("主行距 %.1fpt；行高 >1.3×主行距 的行数 %d" % (pitch, sum(1 for h in heights if h > pitch * 1.3)))

# 跨行合并：某条横向 y 上，线段的 x 覆盖不连续 → 缺线处即跨行合并
full = max(s[2] for s in segs) - min(s[1] for s in segs)
merged = []
for y in HY:
    xs = sorted((s[1], s[2]) for s in segs if abs(s[0] - y) < 0.6)
    if not xs:
        continue
    cover = 0.0
    cur = None
    for a, b in xs:
        if cur is None:
            cur = [a, b]
        elif a <= cur[1] + 2:
            cur[1] = max(cur[1], b)
        else:
            cover += cur[1] - cur[0]; cur = [a, b]
    if cur:
        cover += cur[1] - cur[0]
    if cover < full * 0.9:
        merged.append(dict(y=y, covered=round(cover, 1), total=round(full, 1)))

# 文本：OCR 补字
words = []
with open(J, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        if d["page"] == PAGE:
            words.append(dict(x0=d["x0"] / S, y0=d["y0"] / S, x1=d["x1"] / S, y1=d["y1"] / S,
                              text=d["text"]))
VX = sorted({v[0] for v in vsegs})
def col_of(x):
    for i in range(len(VX) - 1):
        if VX[i] - 2 <= x <= VX[i + 1] + 2:
            return i
    return None
grid = defaultdict(list)
for w in words:
    cx, cy = (w["x0"] + w["x1"]) / 2, (w["y0"] + w["y1"]) / 2
    r = next((i for i in range(len(HY) - 1) if HY[i] - 2 <= cy <= HY[i + 1] + 2), None)
    c = col_of(cx)
    if r is not None and c is not None:
        grid[(r, c)].append(w)
uh = [(r, c) for (r, c), ws in grid.items() if any(w["text"].strip() == "单位" for w in ws)]
hdr_r = min(r for r, _ in uh) if uh else None
unit_c = [c for r, c in uh if r == hdr_r]
ncol = len(VX) - 1
rowsout = []
for r in range(len(HY) - 1):
    cells = ["".join(w["text"] for w in sorted(grid.get((r, c), []), key=lambda w: w["x0"]))
             for c in range(ncol)]
    rowsout.append(dict(r=r, y0=HY[r], y1=HY[r + 1], h=round(HY[r + 1] - HY[r], 1), cells=cells))

json.dump(dict(page=PAGE, hline_count=len(segs), hline_y=HY, heights=heights,
               pitch=pitch, merged_boundaries=merged, vline_x=VX,
               unit_col=unit_c, header_row=hdr_r,
               rows=[dict(r=x["r"], y0=x["y0"], y1=x["y1"], h=x["h"], cells=x["cells"]) for x in rowsout]),
          open(os.path.join(GATE, "p54_几何.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("合并边（覆盖不足 90%% 的横线）：%d 条 → %s" % (len(merged), merged[:4]))

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
db = [dict(x) for x in con.execute("""select id,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
        price,hard_error from info_price where issue='2021-06' and page=54 order by cast(seq as int)""")]
con.close()
print("\np54 库内 %d 行｜硬错误 %d 行" % (len(db), sum(1 for x in db if x["hard_error"])))
mc = 0
for x in rowsout:
    if not x["cells"] or not any(x["cells"]):
        continue
    nm = x["cells"][1] if len(x["cells"]) > 1 else ""
    unit = x["cells"][unit_c[0]] if unit_c and len(x["cells"]) > unit_c[0] else ""
    prices = [c for c in x["cells"] if any(ch.isdigit() for ch in c)]
    print("   行r%-2d h%-5s 名称=%-18s 单位=%-5r 数值格=%s"
          % (x["r"], x["h"], nm[:18], unit, prices[-3:] if prices else []))
print("\n-> _gate/p54_几何.json")
doc.close()
