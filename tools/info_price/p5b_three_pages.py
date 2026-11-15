# -*- coding: utf-8 -*-
"""P5-b 推广：p58 / p104 / p123 三页线格抽取，只取「单位列 cell」，与库内 57 行比对。
只读，输出 _gate\P5-b_三页.csv
"""
import csv, json, os, re, sys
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
PAGES = (58, 104, 123)

words = defaultdict(list)
with open(J, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        if d["page"] in PAGES:
            words[d["page"]].append(dict(x0=d["x0"] / S, y0=d["y0"] / S, x1=d["x1"] / S, y1=d["y1"] / S, text=d["text"]))
doc = fitz.open(PDF)
grids = {}
for p in PAGES:
    pg = doc[p - 1]
    hy, vx = set(), set()
    for d in pg.get_drawings():
        for it in d["items"]:
            if it[0] == "l":
                a, b = it[1], it[2]
                if abs(a.y - b.y) < 0.6 and abs(a.x - b.x) > 15:
                    hy.add(round(a.y, 1))
                elif abs(a.x - b.x) < 0.6 and abs(a.y - b.y) > 6:
                    vx.add(round(a.x, 1))
            elif it[0] == "re":
                r = it[1]
                if r.height < 2:
                    hy.add(round(r.y0, 1))
                if r.width < 2:
                    vx.add(round(r.x0, 1))
    m = lambda v, tol=1.2: [x for i, x in enumerate(sorted(v)) if i == 0 or x - sorted(v)[i - 1] > tol]
    HY, VX = m(hy), m(vx)
    cell = defaultdict(list)
    for w in words[p]:
        cx, cy = (w["x0"] + w["x1"]) / 2, (w["y0"] + w["y1"]) / 2
        r = next((i for i in range(len(HY) - 1) if HY[i] - 2 <= cy <= HY[i + 1] + 2), None)
        c = next((i for i in range(len(VX) - 1) if VX[i] - 2 <= cx <= VX[i + 1] + 2), None)
        if r is not None and c is not None:
            cell[(r, c)].append(w)
    uh = [(r, c) for (r, c), ws in cell.items() if any(x["text"].strip() == "单位" for x in ws)]
    grids[p] = dict(HY=HY, VX=VX, cell=cell, unit_c=(min(r for r, _ in uh), [c for r, c in uh if r == min(x for x, _ in uh)]) if uh else (None, []))
    print("p%-4s 网格 %d×%d，单位列 %s" % (p, len(HY) - 1, len(VX) - 1, grids[p]["unit_c"][1]))

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select id,page,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
        price,hard_error from info_price where issue='2021-06' and page in (58,104,123)
        and ifnull(hard_error,'')<>'' order by page,cast(seq as int)""" )]
con.close()

def norm(s):
    return re.sub(r"[\s（）()、,，]", "", s or "")

out = []
for r in rows:
    g = grids[r["page"]]
    hdr_r, uc = g["unit_c"]
    if hdr_r is None:
        out.append(dict(id=r["id"], 页=r["page"], 名称=r["name"], 库内单位=r["unit"], 线格单位="", 判定="无单位表头"))
        continue
    key = norm(r["name"])[:4]
    hit = None
    for rr in range(hdr_r + 1, len(g["HY"]) - 1):
        cells = ["".join(x["text"] for x in sorted(g["cell"].get((rr, cc), []), key=lambda z: z["x0"]))
                 for cc in range(len(g["VX"]) - 1)]
        if any(key and key in norm(c) for c in cells):
            hit = (rr, cells)
            break
    if not hit:
        out.append(dict(id=r["id"], 页=r["page"], 名称=r["name"], 库内单位=r["unit"], 线格单位="", 判定="线格未匹配名称"))
        continue
    rr, cells = hit
    u = cells[uc[0]] if uc and len(cells) > uc[0] else ""
    ok = unit_ok(u)[0] if u else False
    out.append(dict(id=r["id"], 页=r["page"], 名称=r["name"], 库内单位=r["unit"], 线格单位=u,
                    判定="单位已取" if ok else ("格内多值" if len(u) > 6 else "格内无/不可识别")))

with open(os.path.join(GATE, "P5-b_三页.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
c = Counter(x["判定"] for x in out)
print("\n三页 %d 行：%s" % (len(out), dict(c)))
cp = Counter((x["页"], x["判定"]) for x in out)
print("按页：", dict(cp))
agree = sum(1 for x in out if x["判定"] == "单位已取" and x["库内单位"].strip()
            and unit_ok(x["线格单位"])[1] == unit_ok(x["库内单位"])[1])
confl = sum(1 for x in out if x["判定"] == "单位已取" and x["库内单位"].strip()
            and unit_ok(x["线格单位"])[1] != unit_ok(x["库内单位"])[1])
print("库内已有单位的行中：一致 %d、冲突 %d" % (agree, confl))
print("-> _gate/P5-b_三页.csv")
doc.close()
