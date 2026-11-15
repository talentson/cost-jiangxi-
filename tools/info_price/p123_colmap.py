# -*- coding: utf-8 -*-
"""p123 列对应（修正版）：用线格展开表（行/序号/名称/规格/单位/城市列/价格）与库内 28 行比对。"""
import csv, os, re, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
rows = list(csv.reader(open(os.path.join(GATE, "P5-b_p123线格抽取.csv"), encoding="utf-8-sig")))
hdr, body = rows[0], rows[1:]
print("表头：", hdr)
group = defaultdict(dict)
for b in body:
    if len(b) < 7:
        continue
    key = (b[2].strip(), b[3].strip())
    group[key][b[5].strip()] = b[6].strip()
print("线格材料行 %d；列顺序 %s" % (len(group), list(next(iter(group.values())).keys())))

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
db = [dict(r) for r in con.execute("""select id,seq,name,ifnull(spec,'') spec,price,ifnull(city,'') city,
        ifnull(price_scope,'') scope,ifnull(unit,'') unit from info_price
        where issue='2021-06' and page=123 order by cast(seq as int)""")]
con.close()

def nm(s):
    return re.sub(r"[\s（）()]", "", s or "")

out = []
for r in db:
    best, score = None, 0
    for k in group:
        a = nm(k[0])
        if not a:
            continue
        s = sum(1 for ch in set(a) if ch in nm(r["name"]))
        if s > score:
            best, score = k, s
    vals = group.get(best, {}) if best else {}
    order = list(vals.keys())
    p = float(r["price"] or 0)
    hit = [i + 1 for i, cname in enumerate(order) if vals.get(cname) and abs(float(vals[cname]) - p) < 0.01]
    out.append(dict(id=r["id"], 序号=r["seq"], 名称=r["name"], 规格=r["spec"], 库内价=r["price"],
                    库内城市=r["city"], 库内口径=r["scope"], 线格名称=(best[0] if best else ""),
                    线格规格=(best[1] if best else ""),
                    **{("列%d_%s" % (i + 1, cname)): vals.get(cname, "") for i, cname in enumerate(order)},
                    等于第几列=(",".join(map(str, hit)) if hit else "未命中")))
fn = ["id", "序号", "名称", "规格", "库内价", "库内城市", "库内口径", "线格名称", "线格规格"] + \
     [k for k in out[0] if k.startswith("列")] + ["等于第几列"]
with open(os.path.join(GATE, "p123_列对应.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=fn); w.writeheader()
    for x in out:
        w.writerow({k: x.get(k, "") for k in fn})
cnt = Counter(x["等于第几列"] for x in out)
print("库内 %d 行 → 列对应：%s" % (len(out), dict(cnt)))
for x in out[:8]:
    print("   %s %-10s 价%-9s 线格名%-10s 列=%s" % (x["id"], x["名称"][:10], x["库内价"], x["线格名称"][:10], x["等于第几列"]))
print("-> _gate/p123_列对应.csv")
