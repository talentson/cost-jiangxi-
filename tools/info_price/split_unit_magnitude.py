# -*- coding: utf-8 -*-
"""按现库重做「单位量级错标」两类拆分（旧 189 条已作废，这里用新口径重算）。

可修：把单位按 1000/0.001（t↔kg、千块↔块、m3↔L）换算后，price_norm 落回族中位的 0.5–2 倍内
       → 改单位不改价，unit_src='推断·量级校正'、unit_fix=1，行仍可用
不可修：换算后仍偏离中位 >2 倍 → 串格/多打零，置 usable=0
"""
import sqlite3, sys
from collections import defaultdict, Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T
from gate_units import CONV

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select id,issue,page,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
        price,ifnull(unit_norm,'') un, ifnull(price_norm,0) pn from info_price
        where ifnull(usable,1)=1 and price>0""")]
dist = defaultdict(list)
for r in rows:
    if r["un"] in CONV and r["pn"]:
        dist[(T.info_family_of(r["name"], r["spec"], r["unit"]), r["un"])].append(r["pn"])


def med(v):
    v = sorted(v)
    return v[len(v) // 2] if v else 0


M = {g: med(v) for g, v in dist.items() if len(v) >= 5}
FACT = {"kg": [1000.0, 0.001], "t": [1000.0, 0.001], "块": [1000.0, 0.001],
        "千块": [1000.0, 0.001], "m3": [1000.0, 0.001], "l": [1000.0, 0.001]}
fix, bad = [], []
for r in rows:
    if r["un"] not in CONV or not r["pn"]:
        continue
    g = (T.info_family_of(r["name"], r["spec"], r["unit"]), r["un"])
    m = M.get(g)
    if not m:
        continue
    ratio = r["pn"] / m
    if 0.5 <= ratio <= 2:
        continue
    n = g[1]
    hit = None
    for f in FACT.get(n, []):
        if 0.5 <= (r["pn"] * f) / m <= 2:
            hit = f
            break
    (fix if hit else bad).append((r, g[0], m, ratio, hit))
print("单位量级错标（可修）：%d 行" % len(fix))
print("不可修（串格/多打零）：%d 行" % len(bad))
print("\n可修样例 3 条：")
for r, fam, m, ratio, f in fix[:3]:
    print("   %-22s %-4s 价%-10s 归一%-9.4f 族中位%-9.4f ×%-.0f  ×%g 后回中位 → %s"
          % (r["name"][:22], r["unit"], r["price"], r["pn"], m, ratio, f, fam))
print("\n不可修样例 3 条：")
for r, fam, m, ratio, _ in bad[:3]:
    print("   %-22s %-4s 价%-12s 归一%-10.4f 族中位%-9.4f ×%.0f  → %s"
          % (r["name"][:22], r["unit"], r["price"], r["pn"], m, ratio, fam))
con.close()
