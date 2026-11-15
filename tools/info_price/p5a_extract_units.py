# -*- coding: utf-8 -*-
"""P5-a 第 3 步（上）：p58/p104/p123 按「单位列表头 x 中心」取单位，输出候选与距离。
不写库。产物：_gate\p5a_candidates.csv
"""
import csv, json, os, sys
from collections import defaultdict, Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
from gate_units import unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\p5a_candidates.csv"
PAGES = (58, 104, 123)
UNIT_TOKENS = {"t", "kg", "m", "m2", "m3", "l", "个", "套", "块", "千块", "张", "根", "樘",
               "吨", "米", "立方米", "平方米", "千克", "公斤", "株", "芽", "丛", "节", "支",
               "箱", "棵", "束", "盆", "袋", "包", "筒", "盘", "捆", "副", "对", "片", "座",
               "kwh", "kw/h", "度", "月", "次", "项", "天", "m²", "m³"}

words = defaultdict(list)
with open(J, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        if d["page"] in PAGES:
            words[d["page"]].append(d)

col = {}
for p, ws in words.items():
    u = [w for w in ws if w["text"].strip() == "单位"]
    if u:
        w0 = u[0]
        col[p] = (w0["x0"] + w0["x1"]) / 2
        print("p%-4s 单位列表头 x 中心 %.0f（词框 %.0f–%.0f）" % (p, col[p], w0["x0"], w0["x1"]))
    else:
        print("p%-4s 未找到『单位』表头" % p)

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select id,page,name,ifnull(spec,'') spec,price,ifnull(unit,'') unit,
        hard_error from info_price where issue='2021-06' and page in (58,104,123)
        and ifnull(hard_error,'')<>'' order by page""" )]
con.close()


def ptok(p):
    if not p:
        return []
    s = ("%.2f" % float(p)).rstrip("0").rstrip(".")
    return list({s, "%.2f" % float(p), str(int(float(p))) if float(p) == int(float(p)) else s})


recs, hit, amb, none_ = [], 0, 0, 0
for r in rows:
    ws = words.get(r["page"], [])
    c = col.get(r["page"])
    tk = ptok(r["price"])
    pw = [w for w in ws if w["text"].strip().replace(",", "") in tk] if tk else []
    if not (pw and c):
        none_ += 1
        recs.append(dict(id=r["id"], 页=r["page"], 名称=r["name"], 价格=r["price"],
                         单位列x="", 取到="", 距列心="", 判定="无价格框或表头"))
        continue
    y = (pw[0]["y0"] + pw[0]["y1"]) / 2
    band = [w for w in ws if abs((w["y0"] + w["y1"]) / 2 - y) <= 16]
    cands = [w for w in band if w["text"].strip() in UNIT_TOKENS]
    if not cands:
        none_ += 1
        recs.append(dict(id=r["id"], 页=r["page"], 名称=r["name"], 价格=r["price"],
                         单位列x="%.0f" % c, 取到="", 距列心="", 判定="带内无单位词"))
        continue
    best = min(cands, key=lambda w: abs((w["x0"] + w["x1"]) / 2 - c))
    dist = abs((best["x0"] + best["x1"]) / 2 - c)
    ok = unit_ok(best["text"])[0]
    verdict = "候选" if (ok and dist <= 60) else ("距离过远" if ok else "认不出")
    if verdict == "候选":
        hit += 1
    recs.append(dict(id=r["id"], 页=r["page"], 名称=r["name"], 价格=r["price"],
                     单位列x="%.0f" % c, 取到=best["text"], 距列心="%.0f" % dist, 判定=verdict))

with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(recs[0].keys()))
    w.writeheader(); w.writerows(recs)
print("\n目标 %d 行｜候选 %d｜未取到 %d" % (len(rows), hit, none_))
print("判定分布：", dict(Counter(x["判定"] for x in recs)))
print("->", OUT)
