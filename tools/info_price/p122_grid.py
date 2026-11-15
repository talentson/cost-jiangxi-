# -*- coding: utf-8 -*-
"""p122 串列：线格取原图 unit/price（用矢量线 + OCR 补字），落 p122_串列清单.csv。"""
import csv, json, os, sys
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import fitz, sqlite3

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
S = 2155.0 / 842.0
PAGE = 122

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
        ws.append(dict(x=(d["x0"]+d["x1"])/2/S, y=(d["y0"]+d["y1"])/2/S, t=d["text"]))
cell = defaultdict(list)
for w in ws:
    r = next((i for i in range(len(HY)-1) if HY[i]-2 <= w["y"] <= HY[i+1]+2), None)
    c = next((i for i in range(len(VX)-1) if VX[i]-2 <= w["x"] <= VX[i+1]+2), None)
    if r is not None and c is not None: cell[(r, c)].append(w["t"])
rows = {r: ["".join(cell.get((r, c), [])) for c in range(len(VX)-1)] for r in range(len(HY)-1)}
print("p122 网格 %d×%d；表头行候选：" % (len(HY)-1, len(VX)-1))
hdr = next((r for r, cs in rows.items() if any("材料名称" in c for c in cs)), None)
print("   ", rows.get(hdr))
gmap = {}
for r, cs in rows.items():
    if cs and cs[0].strip().isdigit():
        gmap[cs[0].strip()] = cs

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
db = [dict(x) for x in con.execute("""select id,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
        price,ifnull(city,'') city from info_price where issue='2021-06' and page=122
        order by cast(seq as int)""")]
con.close()
out = []
for x in db:
    cs = gmap.get(str(x["seq"]).strip())
    bad = (not x["unit"].strip()) or (x["price"] and x["price"] < 100)
    if not bad:
        continue
    # 原图：格内找单位词与价格数字
    unit_raw = next((c for c in (cs or []) if c.strip() in ("t", "m3", "m²", "m", "个", "kg", "千块", "套")), "")
    price_raw = next((c for c in (cs or []) if c.replace(".", "").isdigit() and float(c) > 100), "")
    out.append(dict(id=x["id"], 序号=x["seq"], 名称=x["name"], 库内unit=x["unit"], 库内price=x["price"],
                    原图unit=unit_raw, 原图price=price_raw, 原图整行=" | ".join((cs or [])[:8])[:70]))
with open(os.path.join(GATE, "p122_串列清单.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["id", "序号", "名称", "库内unit", "库内price", "原图unit", "原图price", "原图整行"])
    w.writeheader(); w.writerows(out)
print("串列行 %d：" % len(out))
for x in out:
    print("   %s 序%-3s %-16s 库内%-5r/%-7s 原图 %-4r/%-7s | %s"
          % (x["id"], x["序号"], x["名称"][:16], x["库内unit"], x["库内price"], x["原图unit"], x["原图price"], x["原图整行"][:44]))
doc.close()
