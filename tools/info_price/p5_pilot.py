# -*- coding: utf-8 -*-
"""P5 试点：用 Chief 已跑好的 2021-06 OCR 块（含坐标），按「价格串找框 → 取 y 带 → 带内取单位词」
给单位空/价格空的行做行级定位，统计可回收行数（不写库，先出评估数）。
产物：_gate\p5_pilot_202106.csv
"""
import csv, json, os, sys
from collections import defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
from thesaurus import norm_unit
from gate_units import unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\p5_pilot_202106.csv"

words = defaultdict(list)
with open(J, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        words[d["page"]].append(d)
print("OCR 块：%d 页 / %d 词" % (len(words), sum(len(v) for v in words.values())))
p0 = sorted(words)[0]
print("样例词：", {k: words[p0][0][k] for k in words[p0][0] if k != "text"}, repr(words[p0][0]["text"]))

UNIT_TOKENS = {"t", "kg", "m", "m2", "m3", "l", "个", "套", "块", "千块", "张", "根", "樘",
               "吨", "米", "立方米", "平方米", "千克", "公斤", "株", "芽", "丛", "节", "支",
               "箱", "棵", "束", "盆", "袋", "包", "筒", "盘", "捆", "副", "对", "片", "座",
               "kwh", "kw/h", "度", "月", "次", "项", "天"}
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select id,page,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
        price,hard_error from info_price where issue='2021-06' and usable=0
        and ifnull(hard_error,'')<>''""")]
con.close()
print("待修行 %d" % len(rows))

def ptok(p):
    if p is None: return []
    s = ("%.2f" % float(p)).rstrip("0").rstrip(".")
    return list({s, "%.2f" % float(p), str(int(float(p))) if float(p) == int(float(p)) else s})

recs, got_unit, got_price, nohit = [], 0, 0, 0
for r in rows:
    ws = words.get(r["page"]) or words.get(r["page"] - 1) or words.get(r["page"] + 1) or []
    tk = ptok(r["price"])
    cands = [w for w in ws if w["text"].strip().replace(",", "") in tk] if tk else []
    key = (r["name"] or "")[:4]
    nm = [w for w in ws if key and key in w["text"]]
    y = None
    if cands:
        y = (cands[0]["y0"] + cands[0]["y1"]) / 2
    elif nm:
        y = (nm[0]["y0"] + nm[0]["y1"]) / 2
    if y is None:
        nohit += 1
        recs.append(dict(id=r["id"], 页=r["page"], 名称=r["name"], 单位=r["unit"], 价=r["price"],
                         定位="失败", 带内单位="", 判定="未定位"))
        continue
    band = [w for w in ws if abs((w["y0"] + w["y1"]) / 2 - y) <= 14]
    us = [w["text"].strip() for w in band if w["text"].strip() in UNIT_TOKENS]
    hit = us[0] if us else ""
    verdict = "无单位词"
    if hit:
        ok, un, why = unit_ok(hit)
        if ok:
            verdict = "可回填"
            got_unit += 1
        else:
            verdict = "认不出"
    elif not r["unit"].strip():
        verdict = "带内无单位词"
    recs.append(dict(id=r["id"], 页=r["page"], 名称=r["name"], 单位=r["unit"], 价=r["price"],
                     定位="价格串" if cands else ("名称" if nm else "失败"),
                     带内单位=hit, 判定=verdict))

print("可回填单位 %d 行｜未定位 %d 行｜其余 %d 行" % (got_unit, nohit, len(recs) - got_unit - nohit))
with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(recs[0].keys()))
    w.writeheader(); w.writerows(recs)
print("->", OUT)
from collections import Counter
print("判定分布：", dict(Counter(x["判定"] for x in recs)))
