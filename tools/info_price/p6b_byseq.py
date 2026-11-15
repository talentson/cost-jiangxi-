# -*- coding: utf-8 -*-
"""P6b：行键改为实印序号（按词 y0 归属行带，消除中心归属偏差），抽 10 行裁图回核。"""
import csv, json, os, sys
from collections import defaultdict, Counter
sys.stdout.reconfigure(encoding="utf-8")
import fitz

GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUT = os.path.join(GATE, "_p6b")
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
S = 2155.0 / 842.0
PAGE = 123
os.makedirs(OUT, exist_ok=True)

doc = fitz.open(PDF); pg = doc[PAGE - 1]
hy, vx = set(), set()
for d in pg.get_drawings():
    for it in d["items"]:
        if it[0] == "l":
            a, b = it[1], it[2]
            if abs(a.y - b.y) < 0.6 and abs(a.x - b.x) > 15: hy.add(round(a.y, 1))
            elif abs(a.x - b.x) < 0.6 and abs(a.y - b.y) > 6: vx.add(round(a.x, 1))
        elif it[0] == "re":
            r = it[1]
            if r.height < 2: hy.add(round(r.y0, 1))
            if r.width < 2: vx.add(round(r.x0, 1))
m = lambda v: [x for i, x in enumerate(sorted(v)) if i == 0 or x - sorted(v)[i-1] > 1.2]
HY, VX = m(hy), m(vx)
ws = []
for line in open(J, encoding="utf-8"):
    d = json.loads(line)
    if d["page"] == PAGE:
        ws.append(dict(x0=d["x0"]/S, y0=d["y0"]/S, x1=d["x1"]/S, y1=d["y1"]/S, t=d["text"]))
# 按 y0 归属行带
grid = defaultdict(list)
for w in ws:
    r = next((i for i in range(len(HY)-1) if HY[i]-1 <= w["y0"] < HY[i+1]-1), None)
    c = next((i for i in range(len(VX)-1) if VX[i]-2 <= (w["x0"]+w["x1"])/2 <= VX[i+1]+2), None)
    if r is not None and c is not None:
        grid[(r, c)].append(w)
rows = []
for r in range(len(HY)-1):
    cells = ["".join(w["t"] for w in sorted(grid.get((r, c), []), key=lambda z: z["x0"])) for c in range(len(VX)-1)]
    rows.append(dict(r=r, y0=HY[r], y1=HY[r+1], cells=cells))
print("网格 %d 行 × %d 列" % (len(rows), len(VX)-1))
data = [x for x in rows if x["cells"][0].strip().isdigit()]
secd = [x for x in rows if x["cells"][0].strip() and not x["cells"][0].strip().isdigit()]
print("有实印序号的行 %d；非数据行（分节标题/表头）%d" % (len(data), len(secd)))
print("实印序号：", [x["cells"][0].strip() for x in data])

CITY = ["湘东区", "莲花县", "上栗县", "芦溪县"]
# 城市列索引从表头行取（不写死 9..12）
hdr = next((x for x in rows if any(c.strip() in CITY for c in x["cells"])), None)
cidx = {}
if hdr:
    for i, c in enumerate(hdr["cells"]):
        c = c.strip()
        for ct in CITY:
            if ct in c:
                cidx[ct] = i
print("城市列索引：", cidx, "｜表头：", [c[:8] for c in (hdr["cells"] if hdr else [])])
uidx = next((i for i, c in enumerate(hdr["cells"]) if c.strip() == "单位"), 8) if hdr else 8
recs = []
for x in data:
    seq = x["cells"][0].strip()
    for ct in CITY:
        i = cidx.get(ct)
        if i is None or i >= len(x["cells"]):
            continue
        v = x["cells"][i].strip()
        if v and v.replace(".", "").isdigit():
            recs.append(dict(seq=seq, 名称=x["cells"][5].strip() if len(x["cells"]) > 5 else "",
                             规格=x["cells"][6].strip() if len(x["cells"]) > 6 else "",
                             单位=(x["cells"][uidx].strip() if uidx < len(x["cells"]) else ""),
                             city=ct, price=float(v), y0=x["y0"], y1=x["y1"]))
with open(os.path.join(GATE, "P6b_p123_按实印序号.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(recs[0].keys())); w.writeheader(); w.writerows(recs)
print("重建行 %d（按实印序号键）｜各县区 %s" % (len(recs), dict(Counter(r["city"] for r in recs))))

# 抽 10 行：每县区至少 2 行
pick, seen = [], Counter()
for r in recs:
    if seen[r["city"]] < 3:
        pick.append(r); seen[r["city"]] += 1
    if len(pick) >= 10:
        break
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 16)
except Exception:
    from PIL import ImageFont
    font = ImageFont.load_default()
from PIL import Image, ImageDraw
sheets = []
for r in pick:
    pix = pg.get_pixmap(matrix=fitz.Matrix(S, S))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    band = img.crop((0, max(0, int(r["y0"]*S)-2), img.width, min(img.height, int(r["y1"]*S)+2)))
    sheets.append(("序%s %-10s 单位%-4r %s %s" % (r["seq"], r["名称"][:10], r["单位"], r["city"], r["price"]), band))
W = 1560
sheet = Image.new("RGB", (W, sum(20+b.height+2 for _, b in sheets)), "white")
d = ImageDraw.Draw(sheet); yy = 0
for lab, b in sheets:
    d.text((5, yy+1), lab, fill="black", font=font); yy += 20
    sheet.paste(b.crop((0, 0, min(W, b.width), b.height)), (0, yy)); yy += b.height+2
p = os.path.join(OUT, "verify10.png"); sheet.save(p)
print("-> %s（%d 行）" % (p, len(sheets)))
doc.close()
