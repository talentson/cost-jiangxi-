# -*- coding: utf-8 -*-
"""P6 三页试点：4 列(p123) / 10 列(p111 吉安) / L4 带备注(p104 赣州)。
每页：线格重建 → 与库内差异 → 抽 5 行裁图。只读。
"""
import csv, json, os, re, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import fitz, sqlite3
from PIL import Image, ImageDraw, ImageFont

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUT = os.path.join(GATE, "_p6pilot")
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
S = 2155.0 / 842.0
os.makedirs(OUT, exist_ok=True)
COUNTY = re.compile(r"^[\u4e00-\u9fa5]{2,4}(?:县|区)$")
TARGETS = [(123, "4列"), (115, "10列"), (104, "L4备注列")]

ws = defaultdict(list)
for line in open(J, encoding="utf-8"):
    d = json.loads(line)
    ws[d["page"]].append(dict(x0=d["x0"]/S, y0=d["y0"]/S, x1=d["x1"]/S, y1=d["y1"]/S, t=d["text"]))

doc = fitz.open(PDF)
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 15)
except Exception:
    font = ImageFont.load_default()
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row

allrec, report = [], []
for page, tag in TARGETS:
    pg = doc[page - 1]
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
    grid = defaultdict(list)
    for w in ws[page]:
        r = next((i for i in range(len(HY)-1) if HY[i]-1 <= w["y0"] < HY[i+1]-1), None)
        c = next((i for i in range(len(VX)-1) if VX[i]-2 <= (w["x0"]+w["x1"])/2 <= VX[i+1]+2), None)
        if r is not None and c is not None:
            grid[(r, c)].append(w)
    rows = [dict(r=r, y0=HY[r], y1=HY[r+1],
                 cells=["".join(w["t"] for w in sorted(grid.get((r, c), []), key=lambda z: z["x0"]))
                        for c in range(len(VX)-1)]) for r in range(len(HY)-1)]
    hdr = next((x for x in rows if any("材料名称" in c for c in x["cells"])), None)
    hcells = hdr["cells"] if hdr else []
    si = next((i for i, c in enumerate(hcells) if c.strip() == "序号"), 0)
    ni = next((i for i, c in enumerate(hcells) if "材料名称" in c), 1)
    pi = next((i for i, c in enumerate(hcells) if "规格" in c), 2)
    cidx = {i: c.strip() for i, c in enumerate(hcells) if COUNTY.match(c.strip())}
    uidx = next((i for i, c in enumerate(hcells) if c.strip() == "单位"), None)
    note_i = next((i for i, c in enumerate(hcells) if c.strip() == "备注"), None)
    price_cols = [i for i in cidx] or [i for i, c in enumerate(hcells) if "参考价" in c]
    data = [x for x in rows if si < len(x["cells"]) and x["cells"][si].strip().isdigit() and len(x["cells"][si].strip()) <= 3]
    # 重建
    recs = []
    for x in data:
        for i in price_cols:
            if i >= len(x["cells"]):
                continue
            v = x["cells"][i].strip()
            if not v or not v.replace(".", "").isdigit():
                continue
            recs.append(dict(页=page, seq=x["cells"][si].strip(),
                             名称=(x["cells"][ni] if len(x["cells"]) > ni else "").strip(),
                             规格=(x["cells"][pi] if len(x["cells"]) > pi else "").strip(),
                             单位=(x["cells"][uidx].strip() if uidx is not None and uidx < len(x["cells"]) else ""),
                             city=cidx.get(i, "价格列%d" % i), price=float(v), y0=x["y0"], y1=x["y1"]))
    allrec += recs
    db = [dict(r) for r in con.execute("""select id,seq,name,ifnull(unit,'') unit,price,ifnull(city,'') city
            from info_price where issue='2021-06' and page=? order by cast(seq as int)""", (page,))]
    report.append(dict(页=page, 类型=tag, 数据行=len(data), 重建=len(recs), 库内=len(db),
                       列名="、".join(cidx.values()) or "价格列", 备注列=("有" if note_i is not None else "无")))
    print("p%-4s %-8s 网格 %d×%d｜表头 %s｜城市列 %s｜数据行 %d｜重建 %d｜库内 %d"
          % (page, tag, len(HY)-1, len(VX)-1, hcells[:9], list(cidx.values()), len(data), len(recs), len(db)))
    # 5 行裁图
    pick = recs[:: max(1, len(recs)//5)][:5]
    sheets = []
    for r in pick:
        pix = pg.get_pixmap(matrix=fitz.Matrix(S, S))
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        band = img.crop((0, max(0, int(r["y0"]*S)-2), img.width, min(img.height, int(r["y1"]*S)+2)))
        sheets.append(("序%s %-10s 单位%-4r %s %s" % (r["seq"], r["名称"][:10], r["单位"], r["city"], r["price"]), band))
    if not sheets:
        report[-1]["裁图"] = "0 行可裁"
        print("   裁图：0 行，跳过")
        continue
    W = 1560
    sheet = Image.new("RGB", (W, sum(19+b.height+2 for _, b in sheets)), "white")
    d2 = ImageDraw.Draw(sheet); yy = 0
    for lab, b in sheets:
        d2.text((4, yy), lab, fill="black", font=font); yy += 19
        sheet.paste(b.crop((0, 0, min(W, b.width), b.height)), (0, yy)); yy += b.height+2
    p = os.path.join(OUT, "p%d.png" % page); sheet.save(p)
    print("   裁图 -> %s" % p)
con.close()
with open(os.path.join(GATE, "P6_三页试点.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["页", "seq", "名称", "规格", "单位", "city", "price", "y0", "y1"])
    w.writeheader(); w.writerows(allrec)
md = ["# P6 三页试点（只读，2026-11-12）", "",
      "| 页 | 类型 | 网格列 | 数据行 | 重建行 | 库内行 | 备注 |", "|---|---|---|---|---|---|---|"]
for r in report:
    md.append("| p%s | %s | %s | %d | %d | %d | %s |" % (r["页"], r["类型"], r["列名"], r["数据行"], r["重建"], r["库内"], r["备注列"]))
md += ["", "重建明细见 `P6_三页试点.csv`；每页 5 行回图裁图 `_p6pilot/p{页}.png`。", "",
       "判据：三页各抽 5 行，单位与所列价格逐格一致 ≥9/10（按 5 行折算即需 5/5 或 4.5，实际按 ≥90% 取整判定）。"]
open(os.path.join(GATE, "P6_三页试点.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("-> _gate/P6_三页试点.csv、P6_三页试点.md")
doc.close()



