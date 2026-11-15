# -*- coding: utf-8 -*-
"""城市归属按标题判 + 表-05 四条溯源 + p122 串列清单（全部只读）。"""
import csv, json, os, re, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
REPAIR = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair"
S = 2155.0 / 842.0

CITY = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]
COUNTY = re.compile(r"[\u4e00-\u9fa5]{2,4}(?:县|区)")


def load_blocks(issue):
    ym = issue.replace("-", "")[:6]
    out = defaultdict(list)
    p1 = os.path.join(BLK, "upright_%s.jsonl" % ym)
    if os.path.exists(p1):
        for line in open(p1, encoding="utf-8"):
            d = json.loads(line)
            out[d["page"]].append(dict(y=d["y0"] / S, text=d["text"]))
    if os.path.isdir(REPAIR):
        for f in os.listdir(REPAIR):
            if f.endswith(".ocr.jsonl") and ym[2:6] in f:
                for line in open(os.path.join(REPAIR, f), encoding="utf-8"):
                    d = json.loads(line)
                    out[d["page"]].append(dict(y=d["y0"] / S, text=d["text"]))
    return out


con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select id,issue,page,seq,name,ifnull(spec,'') spec,
        ifnull(unit,'') unit,price,ifnull(city,'') city,ifnull(price_scope,'') scope,
        ifnull(hard_error,'') he from info_price where issue like '2021%'""")]
con.close()
byissue = defaultdict(list)
for r in rows:
    byissue[r["issue"]].append(r)

print("== ① 标题含城市/县区 但整页标『全省』的页 ==")
recs = []
for issue in sorted(byissue):
    bl = load_blocks(issue)
    pages = defaultdict(list)
    for r in byissue[issue]:
        pages[r["page"]].append(r)
    for p, rs in sorted(pages.items()):
        ws = bl.get(p)
        if not ws:
            continue
        ymin = min(w["y"] for w in ws)
        title = "".join(w["text"] for w in sorted([w for w in ws if w["y"] < ymin + 55], key=lambda w: w["y"]))
        city = [c for c in CITY if c + "市" in title or c in title]
        count = sorted(set(COUNTY.findall(title)))
        prov = sum(1 for r in rs if r["city"] == "全省")
        if prov == 0:
            continue
        kind = "L3分县市" if len(count) >= 2 else ("L4某市新增地材" if (city or count) else "")
        if kind:
            recs.append(dict(期次=issue, 页=p, 类型=kind, 标题=title[:40],
                             标题城市="/".join(city) or "", 标题县区="/".join(count[:4]),
                             全省行=prov, 整页行=len(rs)))
print("命中页 %d" % len(recs))
for x in recs[:12]:
    print("   %-9s p%-4s %-14s 全省%-4d %s" % (x["期次"][:9], x["页"], x["类型"], x["全省行"], x["标题"][:30]))
kinds = Counter(x["类型"] for x in recs)
rowsby = {k: sum(x["全省行"] for x in recs if x["类型"] == k) for k in kinds}
print("分类：", dict(kinds), "｜对应全省行数：", rowsby)
with open(os.path.join(GATE, "城市归属_标题判.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(recs[0].keys())) if recs else None
    if w:
        w.writeheader(); w.writerows(recs)

print("\n== ② 表-05 四条溯源 ==")
targets = ["圆钉", "铁钉", "电焊条", "石屑", "标准砖", "烧结普通砖", "红机砖", "页岩砖"]
traced = []
for t in targets:
    q = [r for r in rows if t in r["name"] and r["city"] == "全省" and r["price"]]
    for r in q[:4]:
        traced.append(dict(目标=t, id=r["id"], 期次=r["issue"], 页=r["page"], 序=r["seq"],
                           名称=r["name"], 规格=r["spec"][:12], 单位=r["unit"], 价=r["price"],
                           城市=r["city"], 口径=r["scope"]))
for x in traced[:16]:
    print("   %-6s %s %-9s p%-4s 序%-4s %-10s %-4r %-9s %s"
          % (x["目标"], x["id"], x["期次"][:9], x["页"], x["序"], x["名称"][:10], x["单位"], x["价"], x["城市"]))

print("\n== ③ p122 串列清单 ==")
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
p122 = [dict(r) for r in con.execute("""select id,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
        price,ifnull(city,'') city,ifnull(hard_error,'') he from info_price
        where issue='2021-06' and page=122 order by cast(seq as int)""")]
con.close()
bad = [r for r in p122 if not r["unit"].strip() or (r["spec"] and r["spec"].strip().replace(".", "").isdigit()
                                                     and r["price"] and r["price"] < 100)]
print("p122 共 %d 行，疑似串列 %d 行" % (len(p122), len(bad)))
for r in bad[:8]:
    print("   %s 序%-4s %-12s 规格%-8s 单位%-4r 价%-8s" % (r["id"], r["seq"], r["name"][:12], r["spec"][:8], r["unit"], r["price"]))
with open(os.path.join(GATE, "p122_串列清单.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["id", "序号", "名称", "规格", "单位", "价格", "城市", "硬错误", "原图值"])
    w.writeheader()
    for r in bad:
        w.writerow(dict(id=r["id"], 序号=r["seq"], 名称=r["name"], 规格=r["spec"], 单位=r["unit"],
                        价格=r["price"], 城市=r["city"], 硬错误=r["he"], 原图值="待回图"))

md = ["# 城市归属与表-05 溯源（只读，2026-11-12）", "",
      "## 一、按标题判城市：标题含城市/县区却整页标『全省』", "",
      "| 类型 | 页数 | 对应『全省』行数 |", "|---|---|---|"]
for k in kinds:
    md.append("| %s | %d | %d |" % (k, kinds[k], rowsby[k]))
md += ["", "| 期次 | 页 | 类型 | 标题（前 40 字） | 全省行 | 整页行 |", "|---|---|---|---|---|---|"]
for x in recs:
    md.append("| %s | %s | %s | %s | %d | %d |" % (x["期次"], x["页"], x["类型"], x["标题"], x["全省行"], x["整页行"]))
md += ["", "## 二、表-05 四条溯源", "",
       "| 目标 | id | 期次 | 页 | 序 | 名称 | 单位 | 价 | 城市 |", "|---|---|---|---|---|---|---|---|---|"]
for x in traced:
    md.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |"
              % (x["目标"], x["id"], x["期次"], x["页"], x["序"], x["名称"], x["单位"], x["价"], x["城市"]))
md += ["", "## 三、p122 串列", "",
       "p122 共 %d 行，疑似串列 %d 行（单位空，或 `spec` 为纯数字且价格 <100）。明细见 `p122_串列清单.csv`。" % (len(p122), len(bad))]
open(os.path.join(GATE, "城市归属与表05溯源.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("-> _gate/城市归属与表05溯源.md、城市归属_标题判.csv、p122_串列清单.csv")
