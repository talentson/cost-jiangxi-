# -*- coding: utf-8 -*-
"""单位归一三列：unit（原文不动）/ unit_norm / price_norm + 三遍离群判定。
归一（数学定义，统一到「基准单位」的单价）：
  t  → kg   price_norm = price / 1000
  kg → kg   price_norm = price
  千块 → 块  price_norm = price / 1000
  块 → 块    price_norm = price
  m3 → m3   price_norm = price
  L  → m3   price_norm = price * 1000
  m2/m  不变；套/件/组/副/樘/个/只/张/桶/卷/台班 → unit_norm=NULL（非标准计量）
三遍：① 有 unit_norm 的可比值行；② 与同组中位比 10×~1000× 的（规格档差异候选）；
      ③ 其余超 MAD 的判真错价。
输出：_gate/真错价清单.csv + _gate/单位归一与离群.md
"""
import csv, os, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.join(r"D:\dsh\计价软件", "tools", "info_price"))
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")
CONV = {"t": ("kg", 0.001), "kg": ("kg", 1.0), "千块": ("块", 0.001), "块": ("块", 1.0),
        "m3": ("m3", 1.0), "l": ("m3", 1000.0), "m2": ("m2", 1.0), "m": ("m", 1.0)}


def pct(v, p):
    i = min(len(v) - 1, max(0, int(round(len(v) * p)) - 1))
    return v[i]


con = sqlite3.connect(DB)
cur = con.cursor()
cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
for c in ("unit_norm", "price_norm"):
    if c not in cols:
        cur.execute("alter table info_price add column %s %s" % (c, "text" if c == "unit_norm" else "real"))
rows = cur.execute("select id, name, ifnull(spec,''), ifnull(unit,''), price from info_price").fetchall()
upd, nulls = [], 0
for rid, name, spec, unit, price in rows:
    u = T.norm_unit(unit)
    if u in CONV and price:
        un, k = CONV[u]
        upd.append((un, round(price * k, 6), rid))
    else:
        upd.append((None, None, rid)); nulls += 1
cur.executemany("update info_price set unit_norm=?, price_norm=? where id=?", upd)
con.commit()
tot = len(rows)
print("三列已填：全量 %d，unit_norm=NULL %d（%.2f%%）" % (tot, nulls, 100.0 * nulls / tot))
groups = defaultdict(list)
for rid, name, spec, unit, price in rows:
    u = T.norm_unit(unit)
    if u in CONV and price:
        un, k = CONV[u]
        groups[(T.info_family_of(name, spec, unit), un)].append((rid, price * k, price, unit, name, spec, u, k))
ratio_rows = sum(len(v) for v in groups.values())
print("① 归一后可比值行 %d（%.1f%%）" % (ratio_rows, 100.0 * ratio_rows / tot))
spec_gap, real_bad = [], []
for (fam, un), arr in groups.items():
    vals = sorted(v for _, v, *_ in arr if v and v > 0)
    if len(vals) < 5:
        continue
    p1, p50, p99 = pct(vals, 0.01), pct(vals, 0.5), pct(vals, 0.99)
    mad = pct(sorted(abs(v - p50) for v in vals), 0.5)
    for rid, v, price, unit, name, spec, u, k in arr:
        if not v or v <= 0 or p50 <= 0:
            continue
        r = v / p50
        if 10 <= r <= 1000 or 1 / 1000.0 <= r <= 1 / 10.0:
            spec_gap.append((fam, unit, price, v, p50, r, name, spec, rid))
        elif v < p1 - 3 * mad or v > p99 + 3 * mad or r > 1000 or r < 1 / 1000.0:
            real_bad.append((fam, unit, price, v, p50, r, name, spec, rid))
print("② 10×~1000×（规格档候选，不判错）%d 行" % len(spec_gap))
print("③ 判真错价 %d 行" % len(real_bad))
cur.executemany("update info_price set usable=0, suspect_reason='真错价·归一后仍离群' where id=?",
                [(x[8],) for x in real_bad])
con.commit()
with open(os.path.join(GATE, "真错价清单.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["族", "原文单位", "原文价", "归一价", "组中位", "倍数", "名称", "规格", "id"])
    for x in sorted(real_bad, key=lambda y: -abs(y[5]))[:5000]:
        w.writerow([x[0], x[1], x[2], round(x[3], 4), round(x[4], 4), round(x[5], 1), x[6], x[7], x[8]])
lines = ["# 单位归一与离群三遍", "",
         "| 项 | 行数 | 占比 |", "|---|---|---|",
         "| 全量 | %d | 100%% |" % tot,
         "| `unit_norm=NULL`（非标准计量） | %d | %.2f%% |" % (nulls, 100.0 * nulls / tot),
         "| ① 归一后可比值行 | %d | %.1f%% |" % (ratio_rows, 100.0 * ratio_rows / tot),
         "| ② 10×~1000×（规格档候选，不判错） | %d | — |" % len(spec_gap),
         "| ③ **判真错价（usable=0）** | **%d** | %.2f%% |" % (len(real_bad), 100.0 * len(real_bad) / tot),
         "", "## 真错价 top10", "", "| 族 | 原文单位 | 原文价 | 归一价 | 组中位 | 倍数 | 名称/规格 |", "|---|---|---|---|---|---|---|"]
for x in sorted(real_bad, key=lambda y: -abs(y[5]))[:10]:
    lines.append("| %s | %s | %.2f | %.4f | %.4f | %.1f× | %s %s |"
                 % (x[0], x[1], x[2], x[3], x[4], x[5], (x[6] or "")[:14], (x[7] or "")[:8]))
open(os.path.join(GATE, "单位归一与离群.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n".join(lines[4:9]))
for x in sorted(real_bad, key=lambda y: -abs(y[5]))[:5]:
    print("  %-8s %-3s 原文%-12.2f 归一%-12.4f 中位%-10.4f %.0f× %s" % (x[0], x[1], x[2], x[3], x[4], x[5], (x[6] or "")[:12]))
print("-> _gate/真错价清单.csv、单位归一与离群.md")
con.close()
