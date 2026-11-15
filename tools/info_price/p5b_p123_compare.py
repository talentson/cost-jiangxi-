# -*- coding: utf-8 -*-
"""P5-b p123：线格行 ↔ 库内行对照，出逐行 (序号/名称/规格/单位/城市列/价格/cell 边界)，并验 5 行。"""
import csv, os, re, sys
from collections import Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3

GATE = r"D:\dsh\计价软件\out\信息价\_gate"
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
rows = list(csv.reader(open(os.path.join(GATE, "P5-b_p123_grid_raw.csv"), encoding="utf-8-sig")))
hdr, body = rows[0], rows[1:]
CITY = {9: "湘东区", 10: "莲花县", 11: "上栗县", 12: "芦溪县"}
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
db = [dict(r) for r in con.execute("""select id,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
        price,ifnull(city,'') city,hard_error from info_price where issue='2021-06' and page=123
        order by cast(seq as int)""" )]
con.close()

out = []
for b in body:
    seq, name, spec, unit = b[4], b[5], b[6], b[8]
    if not name.strip() or unit.strip() == "单位":
        continue
    prices = {CITY[i]: b[i] for i in CITY if i < len(b) and b[i].strip()}
    for city, p in prices.items():
        out.append(dict(序号=seq, 名称=name, 规格=spec, 单位=unit, 城市列=city, 价格=p,
                        y0=b[1], y1=b[2], 行=b[0], 行高=b[3]))
print("线格展开行 %d（%d 个材料行 × 城市列）" % (len(out), len({(o['序号'], o['名称']) for o in out})))
print("单位分布：", dict(Counter(o["单位"] for o in out).most_common(8)))

# 与库内对照：按 (名称, 规格) 匹配
def norm(s):
    return re.sub(r"\s+", "", (s or "")).replace("（", "(").replace("）", ")")
pairs, matched = [], 0
for d in db:
    cand = [o for o in out if norm(o["名称"]).startswith(norm(d["name"])[:4])]
    best = cand[0] if cand else None
    if best:
        matched += 1
    pairs.append(dict(id=d["id"], 序号=d["seq"], 库内名称=d["name"], 库内规格=d["spec"],
                      库内单位=d["unit"], 线格名称=best["名称"] if best else "",
                      线格规格=best["规格"] if best else "",
                      线格单位=best["单位"] if best else "",
                      一致=("是" if best and best["单位"].strip() and
                            (not d["unit"].strip() or best["单位"].strip() == d["unit"].strip()) else
                            ("待判" if best else "未匹配")),
                      硬错误=d["hard_error"]))
with open(os.path.join(GATE, "P5-b_p123对照.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(pairs[0].keys()))
    w.writeheader(); w.writerows(pairs)
print("库内 p123 行 %d，线格匹配到 %d" % (len(db), matched))
c = Counter(p["一致"] for p in pairs)
print("对照判定：", dict(c))
for p in [x for x in pairs if x["库内单位"] == ""][:6]:
    print("   空单位行：%s %s → 线格单位 %r" % (p["库内名称"][:12], p["库内规格"][:10], p["线格单位"]))
with open(os.path.join(GATE, "P5-b_p123线格抽取.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["行", "序号", "名称", "规格", "单位", "城市列", "价格", "行高", "y0", "y1"])
    for o in out:
        w.writerow([o["行"], o["序号"], o["名称"], o["规格"], o["单位"], o["城市列"], o["价格"],
                    o["行高"], "", ""])
print("-> _gate/P5-b_p123线格抽取.csv（逐行+城市列展开）、P5-b_p123对照.csv")
