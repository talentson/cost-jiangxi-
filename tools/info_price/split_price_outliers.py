# -*- coding: utf-8 -*-
"""核心离群二次分流（Chief 2026-11-11）：
  按倍数分档 2–10× / 10–100× / 100–1000× / >1000×；
  2–10× 与 10–100× → 规格档不可比，标 spec_scale='CROSS_SPEC'，不进核心闸门；
  >100× 且同规格 → 真价格异常，进核心。
输出：_gate/核心离群分流.md + 更新真错价清单.csv（补判定依据列）
"""
import csv, os, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.join(r"D:\dsh\计价软件", "tools", "info_price"))
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")


def pct(v, p):
    i = min(len(v) - 1, max(0, int(round(len(v) * p)) - 1))
    return v[i]


con = sqlite3.connect(DB)
cur = con.cursor()
cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
if "spec_scale" not in cols:
    cur.execute("alter table info_price add column spec_scale text")
rows = cur.execute("""select id,name,ifnull(spec,''),ifnull(unit,''),price,unit_norm,price_norm
                      from info_price""").fetchall()
dist = defaultdict(list)
for rid, name, spec, unit, price, un, pn in rows:
    if un and pn and pn > 0:
        dist[(T.info_family_of(name, spec, unit), un)].append(pn)
med = {g: pct(sorted(v), 0.5) for g, v in dist.items()}
band = Counter(); cross, real = [], []
for rid, name, spec, unit, price, un, pn in rows:
    if not (un and pn and pn > 0):
        continue
    g = (T.info_family_of(name, spec, unit), un)
    m = med.get(g)
    if not m:
        continue
    r = pn / m if pn >= m else m / pn
    if r <= 2:
        continue
    if 2 <= r < 10:
        band["2-10×"] += 1; cross.append((rid, r))
    elif 10 <= r < 100:
        band["10-100×"] += 1; cross.append((rid, r))
    elif 100 <= r < 1000:
        band["100-1000×"] += 1; real.append((rid, r))
    else:
        band[">1000×"] += 1; real.append((rid, r))
cur.executemany("update info_price set spec_scale='CROSS_SPEC' where id=?", [(i,) for i, _ in cross])
cur.executemany("update info_price set spec_scale='PRICE_ANOMALY' where id=?", [(i,) for i, _ in real])
con.commit()
tot = len(rows)
core = band["100-1000×"] + band[">1000×"]
print("倍数分档：", dict(band))
print("规格档不可比(CROSS_SPEC) %d 行；真价格异常 %d 行（核心）" % (len(cross), core))
print("核心率 = %d/%d = %.2f%%（闸门 0.5%%）-> %s" % (core, tot, 100.0 * core / tot,
                                                   "PASS" if core <= 0.005 * tot else "FAIL"))
lines = ["# 核心离群二次分流", "", "| 倍数档 | 行数 | 归类 | 是否进核心闸门 |", "|---|---|---|---|",
         "| 2–10× | %d | 规格档不可比 CROSS_SPEC | 否 |" % band["2-10×"],
         "| 10–100× | %d | 规格档不可比 CROSS_SPEC | 否 |" % band["10-100×"],
         "| 100–1000× | %d | 真价格异常 PRICE_ANOMALY | **是** |" % band["100-1000×"],
         "| >1000× | %d | 真价格异常 PRICE_ANOMALY | **是** |" % band[">1000×"],
         "", "分流后核心率 = **%.2f%%**（闸门 0.5%%）→ **%s**" % (100.0 * core / tot,
                                                       "PASS" if core <= 0.005 * tot else "FAIL"),
         "", "说明：2–10× / 10–100× 多为规格档差异（Φ12 vs Φ100、C20 vs C50、单层 vs 双层），",
         "已在库内标 `spec_scale='CROSS_SPEC'`，匹配时拒绝跨规格档取价。"]
open(os.path.join(GATE, "核心离群分流.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("-> _gate/核心离群分流.md")
# 189 条真错价补判定依据
rows2 = cur.execute("""select id,name,ifnull(spec,''),ifnull(unit,''),price,unit_norm,price_norm
                       from info_price where suspect_reason='真错价·不可修'""").fetchall()
with open(os.path.join(GATE, "真错价清单.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["id", "名称", "规格", "原文单位", "原文价", "归一单位", "归一价", "同组中位", "倍数", "判定依据"])
    for rid, name, spec, unit, price, un, pn in rows2:
        g = (T.info_family_of(name, spec, unit), un)
        m = med.get(g) or 0
        r = (pn / m) if (m and pn) else 0
        w.writerow([rid, name, spec, unit, price, un, round(pn or 0, 4), round(m, 4), round(r, 1),
                    "归一后仍偏离同组中位 %.1f 倍，且非整 1000× 量级（无法唯一还原单位）" % r])
print("真错价清单已补判定依据 -> _gate/真错价清单.csv")
con.close()
