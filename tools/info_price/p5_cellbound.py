# -*- coding: utf-8 -*-
"""P5 取词修正版：单位词必须落在「本行格子」内（横线定行、竖线定列），不跨行取。
只读，输出 _gate\p5_cellbound.csv 与三个统计数。
"""
import csv, json, os, sys
from collections import defaultdict, Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
import fitz
from gate_units import unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
SCALE = 2155.0 / 842.0          # OCR 坐标 px/pt
UNIT_TOKENS = {"t", "kg", "m", "m2", "m3", "l", "个", "套", "块", "千块", "张", "根", "樘",
               "吨", "米", "立方米", "平方米", "千克", "公斤", "株", "芽", "丛", "节", "支",
               "箱", "棵", "束", "盆", "袋", "包", "筒", "盘", "捆", "副", "对", "片", "座",
               "kwh", "kw/h", "度", "月", "次", "项", "天", "m²", "m³"}

words = defaultdict(list)
with open(J, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        # OCR 坐标是 px，换回 pt 便于和矢量线比较
        words[d["page"]].append(dict(x0=d["x0"] / SCALE, x1=d["x1"] / SCALE,
                                     y0=d["y0"] / SCALE, y1=d["y1"] / SCALE,
                                     text=d["text"], score=d.get("score", 0)))

doc = fitz.open(PDF)
grid = {}
for p in sorted(words):
    pg = doc[p - 1]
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
    def merge(vals, tol=1.2):
        out = []
        for v in sorted(vals):
            if not out or v - out[-1] > tol:
                out.append(v)
        return out
    grid[p] = (merge(hy), merge(vx))
print("网格：%s" % {p: (len(grid[p][0]), len(grid[p][1])) for p in sorted(grid)[:8]})

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select id,page,name,ifnull(spec,'') spec,price,ifnull(unit,'') unit,
        hard_error from info_price where issue='2021-06' and usable=0 and ifnull(hard_error,'')<>''
        order by page""" )]
con.close()

recs, ok_n, amb_n, nou_n = [], 0, 0, 0
for r in rows:
    p = r["page"]
    if p not in words or p not in grid:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 判定="无OCR/无网格"))
        nou_n += 1
        continue
    hy, vx = grid[p]
    ws = words[p]
    ucol = [w for w in ws if w["text"].strip() == "单位"]
    if not ucol:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 判定="无单位列表头"))
        nou_n += 1
        continue
    uc = (ucol[0]["x0"] + ucol[0]["x1"]) / 2
    # 单位列的左右边界：竖线中离 uc 最近的左右两条
    left = max([x for x in vx if x < uc], default=uc - 40)
    right = min([x for x in vx if x > uc], default=uc + 40)
    # 定位行：用名称词（页面上同名前 3 个字），再核对价格是否同一行
    key = (r["name"] or "")[:4]
    nm = [w for w in ws if key and key in w["text"]]
    anchor = nm[0] if nm else None
    if not anchor:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 判定="名称未定位"))
        nou_n += 1
        continue
    yc = (anchor["y0"] + anchor["y1"]) / 2
    # 行边界 = 夹住 yc 的上下横线
    above = [y for y in hy if y <= yc]
    below = [y for y in hy if y >= yc]
    if not above or not below:
        recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到="", 判定="无行线"))
        nou_n += 1
        continue
    y0, y1 = max(above), min(below)
    cell = [w for w in ws if w["x0"] >= left - 2 and w["x1"] <= right + 2
            and w["y0"] >= y0 - 1 and w["y1"] <= y1 + 1]
    # 合并格检测：格内出现多条文字基线 → 该单位格跨了多行（p54 那类）
    base = sorted({round((w["y0"] + w["y1"]) / 2 / 3) for w in cell})
    toks = [w["text"].strip() for w in cell if w["text"].strip() in UNIT_TOKENS]
    if len(base) > 1 and toks:
        got = "|".join(toks); v = "歧义(跨行合并格 %d 行)" % len(base)
        amb_n += 1
    elif len(toks) == 1:
        got = toks[0]
        v = "可用" if unit_ok(got)[0] else "认不出"
        ok_n += 1 if v == "可用" else 0
    elif len(toks) > 1:
        got = "|".join(toks); v = "歧义(格内多单位词)"
        amb_n += 1
    else:
        got = ""; v = "带内无单位词"; nou_n += 1
    recs.append(dict(id=r["id"], 页=p, 名称=r["name"], 价格=r["price"], 取到=got,
                     判定=v, 行高=round(y1 - y0, 1), 列宽=round(right - left, 1)))

with open(os.path.join(GATE, "p5_cellbound.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(recs[0].keys()))
    w.writeheader(); w.writerows(recs)
print("\n目标 %d 行｜可用 %d｜仍歧义 %d｜带内无单位词 %d" % (len(rows), ok_n, amb_n, nou_n))
print("判定分布：", dict(Counter(x["判定"] for x in recs)))
p54 = [x for x in recs if x["页"] == 54]
print("\np54：%d 行｜判定 %s" % (len(p54), dict(Counter(x["判定"] for x in p54))))
print("-> _gate/p5_cellbound.csv")
doc.close()
