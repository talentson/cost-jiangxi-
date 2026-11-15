# -*- coding: utf-8 -*-
"""同族分布离群筛查（不写死区间）：
  按 族+单位 分组，算 P1/P25/P50/P75/P99 与 MAD（中位绝对偏差）；
  超出 P1−3×MAD 或 P99+3×MAD → price_suspect=1、usable=0；
  兜底：price<=0 必标；price 与同族中位差 >50 倍必标。
输出：_gate/离群筛查.md + info_price.price_suspect / suspect_reason
用法：python mad_outlier.py
"""
import os, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.join(r"D:\dsh\计价软件", "tools", "info_price"))
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")


def pct(v, p):
    if not v:
        return 0.0
    i = min(len(v) - 1, max(0, int(round(len(v) * p)) - 1))
    return v[i]


con = sqlite3.connect(DB)
cur = con.cursor()
cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
for c in ("price_suspect", "suspect_reason"):
    if c not in cols:
        cur.execute("alter table info_price add column %s %s" % (c, "integer" if c == "price_suspect" else "text"))
cur.execute("update info_price set price_suspect=0, suspect_reason=null")
rows = cur.execute("select id, name, ifnull(spec,''), ifnull(unit,''), price from info_price").fetchall()
groups = defaultdict(list)
for rid, name, spec, unit, price in rows:
    fam = T.info_family_of(name, spec, unit)
    groups[(fam, T.norm_unit(unit))].append((rid, price or 0.0))
flag, reasons = [], Counter()
for (fam, unit), arr in groups.items():
    vals = sorted(v for _, v in arr)
    n = len(vals)
    p1, p25, p50, p75, p99 = pct(vals, 0.01), pct(vals, 0.25), pct(vals, 0.5), pct(vals, 0.75), pct(vals, 0.99)
    mad = pct(sorted(abs(v - p50) for v in vals), 0.5)
    lo, hi = p1 - 3 * mad, p99 + 3 * mad
    for rid, v in arr:
        why = None
        if v <= 0:
            why = "price<=0"
        elif p50 > 0 and (v / p50 > 50 or v / p50 < 1 / 50.0):
            why = "与同族中位差>50倍"
        elif v < lo or v > hi:
            why = "超出P1-3MAD/P99+3MAD"
        if why:
            flag.append((rid, why))
            reasons[why] += 1
cur.executemany("update info_price set price_suspect=1, suspect_reason=?, usable=0 where id=?",
                [(w, i) for i, w in flag])
con.commit()
print("分组 %d（族+单位）；标 price_suspect=1 共 %d 行" % (len(groups), len(flag)))
for k, v in reasons.most_common():
    print("  %-26s %d" % (k, v))
print("usable=1 行 %d / 全库 %d" % (
    cur.execute("select count(*) from info_price where ifnull(usable,1)=1").fetchone()[0],
    cur.execute("select count(*) from info_price").fetchone()[0]))
# 分族 top
fam_cnt = Counter()
rows2 = cur.execute("""select name, ifnull(spec,''), ifnull(unit,'') from info_price where price_suspect=1""").fetchall()
for name, spec, unit in rows2:
    fam_cnt[T.info_family_of(name, spec, unit)] += 1
lines = ["# 同族分布离群筛查（P1/P25/P50/P75/P99 + MAD）", "",
         "| 原因 | 行数 |", "|---|---|"]
for k, v in reasons.most_common():
    lines.append("| %s | %d |" % (k, v))
lines += ["", "分组（族+单位）%d 个；标 `price_suspect=1` 共 **%d** 行。" % (len(groups), len(flag)), "",
          "| 族 | 被标行数 |", "|---|---|"]
for f, c in fam_cnt.most_common(15):
    lines.append("| %s | %d |" % (f, c))
open(os.path.join(GATE, "离群筛查.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("->", os.path.join(GATE, "离群筛查.md"))
con.close()
