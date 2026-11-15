# -*- coding: utf-8 -*-
"""离群筛查 v2（单位归一到可比值后再算 MAD）：
  单位 → (量纲, 换算到基准的系数)：t→kg×1000、kg×1、m3×1、L×0.001、m2×1、m×1、km×1000、
  千块→块×1000、块/个/只/套/根/张/组/桶/卷×1、台班×1。
  分组 = 族 + 量纲（不再用原始单位字符串）。
  判据：price<=0 必标；换算值超 P1−3MAD / P99+3MAD 必标；
        与同组中位差 >50 倍 → 只登记为「待判」，**不置 usable=0**（先拆因）。
输出：_gate/离群筛查_v2.md（含 top10 例子与成因分布）
"""
import os, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.join(r"D:\dsh\计价软件", "tools", "info_price"))
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")
DIM = {
    "t": ("质量", 1000.0), "kg": ("质量", 1.0),
    "m3": ("体积", 1.0), "l": ("体积", 0.001),
    "m2": ("面积", 1.0),
    "m": ("长度", 1.0), "km": ("长度", 1000.0),
    "千块": ("个数", 1000.0),
    "块": ("个数", 1.0), "个": ("个数", 1.0), "只": ("个数", 1.0), "套": ("个数", 1.0),
    "根": ("个数", 1.0), "张": ("个数", 1.0), "组": ("个数", 1.0), "桶": ("个数", 1.0),
    "卷": ("个数", 1.0), "台班": ("台班", 1.0),
}


def dim_of(unit):
    u = T.norm_unit(unit)
    return DIM.get(u, (u or "其他", 1.0))


def pct(v, p):
    if not v:
        return 0.0
    i = min(len(v) - 1, max(0, int(round(len(v) * p)) - 1))
    return v[i]


con = sqlite3.connect(DB)
cur = con.cursor()
cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
for c in ("price_suspect", "suspect_reason", "suspect_flag"):
    if c not in cols:
        cur.execute("alter table info_price add column %s %s"
                    % (c, "integer" if c != "suspect_reason" else "text"))
cur.execute("update info_price set price_suspect=0, suspect_reason=null, suspect_flag=null")
rows = cur.execute("select id, name, ifnull(spec,''), ifnull(unit,''), ifnull(price,0) from info_price").fetchall()
groups = defaultdict(list)
for rid, name, spec, unit, price in rows:
    fam = T.info_family_of(name, spec, unit)
    d, k = dim_of(unit)
    groups[(fam, d)].append((rid, price * k, unit, name, spec))
flag, pending = [], []
for (fam, d), arr in groups.items():
    vals = sorted(v for _, v, _, _, _ in arr if v and v > 0)
    if len(vals) < 5:
        continue
    p1, p50, p99 = pct(vals, 0.01), pct(vals, 0.5), pct(vals, 0.99)
    mad = pct(sorted(abs(v - p50) for v in vals), 0.5)
    for rid, v, unit, name, spec in arr:
        if v <= 0:
            flag.append((rid, "price<=0")); continue
        if v < p1 - 3 * mad or v > p99 + 3 * mad:
            flag.append((rid, "超P1-3MAD/P99+3MAD")); continue
        if p50 > 0 and (v / p50 > 50 or v / p50 < 1 / 50.0):
            pending.append((rid, v, p50, fam, unit, name, spec, v / p50))
cur.executemany("update info_price set price_suspect=1, suspect_reason=?, usable=0 where id=?",
                [(w, i) for i, w in flag])
cur.executemany("update info_price set suspect_flag='PENDING_50X' where id=?", [(i,) for i, *_ in pending])
con.commit()
print("分组（族+量纲）%d 个" % len(groups))
print("必标 price_suspect=1：%d 行（price<=0 %d、超MAD %d）"
      % (len(flag), sum(1 for _, w in flag if w == "price<=0"),
         sum(1 for _, w in flag if w != "price<=0")))
print("仅登记待判（>50倍，未置不可用）：%d 行" % len(pending))
# top10 与成因分类
cause = Counter()
ex = sorted(pending, key=lambda x: -abs(x[7]))[:10]
for rid, v, p50, fam, unit, name, spec, ratio in pending:
    if "套" in (name or "") or "组" in (name or ""):
        cause["打包件与散件"] += 1
    elif T.extract_spec(name, spec):
        cause["规格档差异"] += 1
    else:
        cause["待人工判（含真错价）"] += 1
lines = ["# 离群筛查 v2（单位归一后）", "",
         "| 项 | 行数 |", "|---|---|",
         "| price<=0（置不可用） | %d |" % sum(1 for _, w in flag if w == "price<=0"),
         "| 超 P1−3MAD/P99+3MAD（置不可用） | %d |" % sum(1 for _, w in flag if w != "price<=0"),
         "| **>50 倍（仅待判，未置不可用）** | **%d** |" % len(pending), "",
         "## top10 待判例子", "",
         "| 族 | 单位 | 该行价 | 组中位 | 倍数 | 名称/规格 |", "|---|---|---|---|---|---|"]
for rid, v, p50, fam, unit, name, spec, ratio in ex:
    lines.append("| %s | %s | %.2f | %.2f | %.1f× | %s %s |"
                 % (fam, unit, v, p50, ratio, (name or "")[:16], (spec or "")[:10]))
lines += ["", "## 待判成因分布", "", "| 成因 | 条数 |", "|---|---|"]
for k, c in cause.most_common():
    lines.append("| %s | %d |" % (k, c))
open(os.path.join(GATE, "离群筛查_v2.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n".join(lines[:8]))
for rid, v, p50, fam, unit, name, spec, ratio in ex:
    print("  %-8s %-4s 价%-10.2f 中位%-10.2f %6.1f× %s %s" % (fam, unit, v, p50, ratio, (name or "")[:14], (spec or "")[:8]))
print("-> _gate/离群筛查_v2.md")
con.close()
