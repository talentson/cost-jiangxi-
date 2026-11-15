# -*- coding: utf-8 -*-
"""同省横向离群 → 候选；纵向邻近期（前后各 3 期）→ 定性；入库打标带判决覆盖率。

判据（Chief/测试 2026-11-13 定稿）：
  候选 = 同品名+同规格+同单位，参照市（其他市本级）≥4 个，MAD/median ≤ 15%，且 |本期−其他市中位|/中位 > 30%
  定性 = 纵向邻近期（同城同品名同规格同单位，期次前后各 3 期，剔除本期）中位偏离 > 30% → 本期突变；否则地域差价
  打标只标不拦。
输出：控制台 + out\\信息价\\_gate\\cross_city_打标_2021-06.csv
"""
import csv
import os
import sqlite3
import statistics
import sys
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
ISSUE = "2021-06"

con = sqlite3.connect(DB)
con.execute("PRAGMA temp_store=MEMORY")
cur = con.cursor()
cols = [d[1] for d in cur.execute("PRAGMA table_info(info_price)")]
if "cross_city_flag" not in cols:
    cur.execute("ALTER TABLE info_price ADD COLUMN cross_city_flag TEXT")

cur.execute("update info_price set cross_city_flag=NULL")

# 全部期次的市本级有价行（纵向用）
allrows = cur.execute("""select id,issue,name,ifnull(spec,''),ifnull(unit,''),city,price,page,seq,
                                ifnull(suspect_flag,''),ifnull(review_flag,''),ifnull(price_src,'')
                         from info_price where price_scope='CITY_市本级' and price>0""").fetchall()
by_cell = defaultdict(list)      # (name,spec,unit,city) -> [(issue,price)]
by_group = defaultdict(list)     # (name,spec,unit) -> rows of this issue
for r in allrows:
    by_cell[(r[2], r[3], r[4], r[5])].append((r[1], r[6]))
    if r[1] == ISSUE:
        by_group[(r[2], r[3], r[4])].append(r)

issues = sorted({r[1] for r in allrows})


def mad(v):
    m = statistics.median(v)
    return statistics.median([abs(x - m) for x in v]) if v else 0


def vertical(name, spec, unit, city, cur_price, cur_issue):
    """邻近期纵向：前后各 3 期（按 issue 排序），剔除本期。"""
    series = [(i, p) for (i, p) in by_cell[(name, spec, unit, city)] if i != cur_issue]
    if not series:
        return None, 0, "无可比历史"
    idx = issues.index(cur_issue)
    near = [p for (i, p) in series if abs(issues.index(i) - idx) <= 3]
    base = near if near else [p for (_, p) in series]
    med = statistics.median(base)
    d = (cur_price - med) / med if med else 0
    vol = "波动" if len(set(round(x, 2) for x in base)) > 1 else "多期未变"
    return d, len(base), vol


cand, judged, skipped = [], 0, 0
for key, lst in by_group.items():
    if len(lst) < 5:
        skipped += len(lst)
        continue
    prices = [x[6] for x in lst]
    for x in lst:
        others = [y[6] for y in lst if y[0] != x[0]]
        if len(others) < 4:
            skipped += 1
            continue
        med = statistics.median(others)
        if not med or mad(others) / med > 0.15:
            skipped += 1
            continue
        judged += 1
        d = (x[6] - med) / med
        if abs(d) > 0.30:
            vd, n, vol = vertical(x[2], x[3], x[4], x[5], x[6], x[1])
            if vd is None:
                kind, note = "无可比历史", "纵向无同城同材历史"
            elif abs(vd) > 0.30:
                kind, note = "本期突变", "邻近期中位 %.4g，本期偏离 %+.1f%%" % (x[6] / (1 + vd), vd * 100)
            else:
                kind, note = "地域差价", "邻近期 %d 期中位偏离 %+.1f%%（%s）" % (n, vd * 100, vol)
            cand.append(dict(id=x[0], name=x[2], spec=x[3], unit=x[4], city=x[5], price=x[6],
                             page=x[7], seq=x[8], dev=round(d, 4), other_med=med,
                             vertical_n=n, vertical_dev=None if vd is None else round(vd, 4),
                             volatility=vol, kind=kind, note=note,
                             marked="有标记" if (x[9] or x[10] or x[11]) else "无标记"))

from collections import Counter
kinds = Counter(c["kind"] for c in cand)
total_cmp = judged + skipped
print("参与比较 %d 行；可判 %d；跳过 %d；判决覆盖率 %.1f%%"
      % (total_cmp, judged, skipped, 100.0 * judged / total_cmp if total_cmp else 0))
print("候选（横向离群）%d 行；定性：" % len(cand), dict(kinds))

cur.executemany("update info_price set cross_city_flag=? where id=?",
                [(c["kind"], c["id"]) for c in cand])
con.commit()

p = os.path.join(GATE, "cross_city_打标_%s.csv" % ISSUE)
with open(p, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(cand[0].keys()) if cand else ["id"])
    w.writeheader()
    w.writerows(cand)
print("-> %s" % p)

sud = [c for c in cand if c["kind"] == "本期突变"]
print("\n本期突变（需回原页）：%d 行" % len(sud))
for c in sud[:12]:
    print("   %-16s %-6s %s→%.4g  %s" % (c["name"][:16], c["city"], c["other_med"], c["price"], c["note"]))
print("\n地域差价样例（含纵向 n 期/波动）：")
for c in [x for x in cand if x["kind"] == "地域差价"][:8]:
    print("   %-16s %-6s 价%-9s 本省中位%-9s %+6.1f%%  纵向%d期 %s"
          % (c["name"][:16], c["city"], c["price"], c["other_med"], c["dev"] * 100,
             c["vertical_n"], c["volatility"]))
con.close()
