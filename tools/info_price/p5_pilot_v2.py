# -*- coding: utf-8 -*-
"""P5 试点 v2：行带高度按页自适应（页内 y 中心间距中位数 × 0.45），重测一致率。"""
import csv, json, os, sys
from collections import defaultdict, Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
from gate_units import unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\p5_pilot_202106_v2.csv"
UNIT_TOKENS = {"t", "kg", "m", "m2", "m3", "l", "个", "套", "块", "千块", "张", "根", "樘",
               "吨", "米", "立方米", "平方米", "千克", "公斤", "株", "芽", "丛", "节", "支",
               "箱", "棵", "束", "盆", "袋", "包", "筒", "盘", "捆", "副", "对", "片", "座",
               "kwh", "kw/h", "度", "月", "次", "项", "天"}

words = defaultdict(list)
with open(J, encoding="utf-8") as fh:
    for line in fh:
        words[json.loads(line)["page"]].append(json.loads(line))
row_h = {}
for p, ws in words.items():
    ys = sorted({round((w["y0"] + w["y1"]) / 2) for w in ws})
    gaps = [b - a for a, b in zip(ys, ys[1:]) if 8 <= b - a <= 120]
    row_h[p] = sorted(gaps)[len(gaps) // 2] if gaps else 20
print("行高估计样例：", {p: row_h[p] for p in sorted(row_h)[:6]})

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select id,page,name,ifnull(unit,'') unit,price,ifnull(unit_norm,'') un
        from info_price where issue='2021-06' and usable=0 and ifnull(hard_error,'')<>''""")]
con.close()


def ptok(p):
    s = ("%.2f" % float(p)).rstrip("0").rstrip(".")
    return list({s, "%.2f" % float(p), str(int(float(p))) if float(p) == int(float(p)) else s})


recs, same, diff = [], 0, 0
for r in rows:
    ws = words.get(r["page"], [])
    tk = ptok(r["price"]) if r["price"] else []
    c = [w for w in ws if w["text"].strip().replace(",", "") in tk]
    nm = [w for w in ws if (r["name"] or "")[:4] and (r["name"] or "")[:4] in w["text"]]
    if not (c or nm):
        recs.append(dict(id=r["id"], 页=r["page"], 名称=r["name"], 带内单位="", 判定="未定位")); continue
    w0 = (c or nm)[0]
    y = (w0["y0"] + w0["y1"]) / 2
    band = [w for w in ws if abs((w["y0"] + w["y1"]) / 2 - y) <= row_h[r["page"]] * 0.45]
    us = [w["text"].strip() for w in band if w["text"].strip() in UNIT_TOKENS]
    hit = us[0] if us else ""
    ok = bool(hit) and unit_ok(hit)[0]
    verdict = "可回填" if ok else ("带内无单位词" if not hit else "认不出")
    if ok and r["un"]:
        got = hit.lower()
        exp = r["un"].lower()
        hitok = got == exp or (got, exp) in (("吨", "t"), ("米", "m"), ("平方米", "m2"),
                                             ("立方米", "m3"), ("m²", "m2"), ("m³", "m3"))
        same += 1 if hitok else 0
        diff += 0 if hitok else 1
        verdict = "可回填·一致" if hitok else "可回填·不一致"
    recs.append(dict(id=r["id"], 页=r["page"], 名称=r["name"], 带内单位=hit, 判定=verdict))

with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(recs[0].keys()))
    w.writeheader(); w.writerows(recs)
n_ok = sum(1 for x in recs if x["判定"].startswith("可回填"))
print("判定分布：", dict(Counter(x["判定"] for x in recs)))
print("可回填 %d 行｜与库内推断一致 %d / 不一致 %d → 一致率 %.1f%%" % (n_ok, same, diff, 100.0 * same / max(1, same + diff)))
print("->", OUT)
