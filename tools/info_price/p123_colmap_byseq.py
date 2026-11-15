# -*- coding: utf-8 -*-
"""p123 列对应（按序号精确配对，修正名称配对误差）。"""
import csv, os, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
raw = list(csv.reader(open(os.path.join(GATE, "P5-b_p123线格抽取.csv"), encoding="utf-8-sig")))
# 展开表列：行,序号,名称,规格,单位,城市列,价格
gseq = defaultdict(dict)
for b in raw[1:]:
    if len(b) < 7 or not b[1].strip().isdigit():
        continue
    gseq[int(b[1])][b[5].strip()] = b[6].strip()
order = ["湘东区", "莲花县", "上栗县", "芦溪县"]
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
db = [dict(r) for r in con.execute("""select id,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
        price,ifnull(city,'') city,ifnull(price_scope,'') scope from info_price
        where issue='2021-06' and page=123 order by cast(seq as int)""")]
con.close()
out = []
for r in db:
    row = gseq.get(int(r["seq"])) if str(r["seq"]).strip().isdigit() else None
    if not row:
        out.append(dict(id=r["id"], 序号=r["seq"], 名称=r["name"], 规格=r["spec"], 库内价=r["price"],
                        库内city=r["city"], 湘东="", 莲花="", 上栗="", 芦溪="", 等于第几列="序号未配对"))
        continue
    vals = [row.get(c, "") for c in order]
    p = float(r["price"] or 0)
    hit = [i + 1 for i, v in enumerate(vals) if v and abs(float(v) - p) < 0.01]
    out.append(dict(id=r["id"], 序号=r["seq"], 名称=r["name"], 规格=r["spec"], 库内价=r["price"],
                    库内city=r["city"], 湘东=vals[0], 莲花=vals[1], 上栗=vals[2], 芦溪=vals[3],
                    等于第几列=(",".join(map(str, hit)) if hit else "未命中"))
fn = ["id", "序号", "名称", "规格", "库内价", "库内city", "湘东", "莲花", "上栗", "芦溪", "等于第几列"]
with open(os.path.join(GATE, "p123_列对应.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=fn); w.writeheader(); w.writerows(out)
c = Counter(x["等于第几列"] for x in out)
print("按序号配对：库内 %d 行 → %s" % (len(out), dict(c)))
for x in out:
    print("   %s 序%-4s %-12s 价%-8s 湘东%-8s 莲花%-8s 上栗%-8s 芦溪%-8s → %s"
          % (x["id"], x["序号"], x["名称"][:12], x["库内价"], x["湘东"], x["莲花"], x["上栗"], x["芦溪"], x["等于第几列"]))
