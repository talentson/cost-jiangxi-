# -*- coding: utf-8 -*-
"""三件只读活收官：① 标题判城市（宽 y 带 + 关键词）② 表05 四条溯源（含 407.77）③ p122 串列原图值。"""
import csv, json, os, re, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
import fitz

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
REPAIR = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
S = 2155.0 / 842.0
CITY = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]
CNTY = re.compile(r"[\u4e00-\u9fa5]{2,4}(?:县|区)")

def blocks(issue):
    ym = issue.replace("-", "")[:6]
    out = defaultdict(list)
    p1 = os.path.join(BLK, "upright_%s.jsonl" % ym)
    if os.path.exists(p1):
        for line in open(p1, encoding="utf-8"):
            d = json.loads(line); out[d["page"]].append((d["y0"] / S, d["x0"] / S, d["text"]))
    if os.path.isdir(REPAIR):
        for f in os.listdir(REPAIR):
            if f.endswith(".ocr.jsonl") and ym[2:6] in f:
                for line in open(os.path.join(REPAIR, f), encoding="utf-8"):
                    d = json.loads(line); out[d["page"]].append((d["y0"] / S, d["x0"] / S, d["text"]))
    return out

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select id,issue,page,seq,name,ifnull(spec,'') spec,
        ifnull(unit,'') unit,price,ifnull(city,'') city from info_price where issue like '2021%'""")]
con.close()
byi = defaultdict(list)
for r in rows:
    byi[r["issue"]].append(r)

recs = []
for issue in sorted(byi):
    bl = blocks(issue)
    pages = defaultdict(list)
    for r in byi[issue]:
        pages[r["page"]].append(r)
    for p, rs in sorted(pages.items()):
        ws = bl.get(p)
        if not ws:
            continue
        ymin = min(w[0] for w in ws)
        top = [w for w in ws if w[0] < ymin + 150]
        title = "".join(w[2] for w in sorted(top, key=lambda w: (w[0], w[1])))
        city = [c for c in CITY if c in title]
        cnty = sorted(set(CNTY.findall(title)))
        prov = sum(1 for r in rs if r["city"] == "全省")
        if not prov or not (city or cnty):
            continue
        kind = "L3分县市" if len(cnty) >= 2 else "L4某市新增地材"
        recs.append(dict(期次=issue, 页=p, 类型=kind, 标题=title[:46],
                         标题市="/".join(c + "市" for c in city), 标题县区="/".join(cnty[:4]),
                         库内city=Counter(r["city"] for r in rs).most_common(1)[0][0],
                         行数=len(rs), 全省行=prov))
print("① 标题含市/县区却整页标全省：%d 页" % len(recs))
print("   类型分布：", dict(Counter(x["类型"] for x in recs)))
print("   行数合计：", dict(Counter(x["类型"] for x in recs) and {k: sum(x["全省行"] for x in recs if x["类型"] == k) for k in ("L3分县市", "L4某市新增地材")}))
for x in recs[:10]:
    print("   %-9s p%-4s %-12s 全省%-4d %s" % (x["期次"][:9], x["页"], x["类型"], x["全省行"], x["标题"][:34]))

print("\n② 表-05 溯源")
targets = ["圆钉", "铁钉", "电焊条", "石屑", "标准砖"]
tr = []
for t in targets:
    q = [r for r in rows if t in r["name"] and r["price"]]
    for r in q:
        tr.append(dict(目标=t, id=r["id"], 期次=r["issue"], 页=r["page"], 序=r["seq"],
                       名称=r["name"], 单位=r["unit"], 价=r["price"], 城市=r["city"]))
print("   407.77 及 400–415 的砖类：")
for r in rows:
    if "砖" in r["name"] and r["price"] and 395 <= float(r["price"]) <= 420:
        print("      %s %-9s p%-4s 序%-4s %-14s %-4r %-8s %s" % (r["id"], r["issue"][:9], r["page"], r["seq"],
                                                              r["name"][:14], r["unit"], r["price"], r["city"]))

print("\n③ p122 串列（线格取原图 unit/price）")
g = list(csv.reader(open(os.path.join(GATE, "P5-b_p123_grid_raw.csv"), encoding="utf-8-sig")))  # 仅占位
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
p122 = [dict(r) for r in con.execute("""select id,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
        price from info_price where issue='2021-06' and page=122 order by cast(seq as int)""")]
con.close()
# p122 线格
doc = fitz.open(PDF); pg = doc[121]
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
with open(os.path.join(REPAIR, "江西省材料价格参考信息2021年第6期.ocr.jsonl"), encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        if d["page"] == 122:
            ws.append(dict(x=(d["x0"]+d["x1"])/2/S, y=(d["y0"]+d["y1"])/2/S, t=d["text"]))
cell = defaultdict(list)
for w in ws:
    r = next((i for i in range(len(HY)-1) if HY[i]-2 <= w["y"] <= HY[i+1]+2), None)
    c = next((i for i in range(len(VX)-1) if VX[i]-2 <= w["x"] <= VX[i+1]+2), None)
    if r is not None and c is not None: cell[(r, c)].append(w["t"])
gridrows = {r: ["".join(cell.get((r, c), [])) for c in range(len(VX)-1)] for r in range(len(HY)-1)}
gmap = {}
for r, cells in gridrows.items():
    if len(cells) > 1 and cells[0].strip().isdigit():
        gmap[cells[0].strip()] = cells
bad = [r for r in p122 if not r["unit"].strip() or (r["price"] and r["price"] < 100)]
out = []
for r in bad:
    cells = gmap.get(str(r["seq"]).strip(), [])
    out.append(dict(id=r["id"], 序号=r["seq"], 名称=r["name"], 库内unit=r["unit"], 库内price=r["price"],
                    原图行=" | ".join(cells)[:80]))
with open(os.path.join(GATE, "p122_串列清单.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
for x in out[:6]:
    print("   %s 序%-3s %-14s 库内%-4r/%-8s 原图 %s" % (x["id"], x["序号"], x["名称"][:14], x["库内unit"], x["库内price"], x["原图行"][:40]))
doc.close()
print("-> p122_串列清单.csv（%d 行）、城市归属_标题判.csv（%d 页）" % (len(out), len(recs)))
with open(os.path.join(GATE, "城市归属_标题判.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(recs[0].keys())); w.writeheader(); w.writerows(recs)
