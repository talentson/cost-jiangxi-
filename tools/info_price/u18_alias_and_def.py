# -*- coding: utf-8 -*-
"""① 把景德镇材料数四个口径写死成文件；② 清省价桶别名跨品目（157 行）。

口径定义（Chief 2026-11-14 定）：
  216 = 景德镇全部行（price>0，含 usable=0 的 22 行）
  176 = 216 − TITLE_p108 回填 40 行（归属落地前）
  194 = 216 中 usable=1 的行数
  213 = 216 按 (name, spec_key, unit, price) 去重——同城同价同名同规格合并
  191 = 194 按同键去重
去重三条件缺一不可：同城 ∧ 同名同规格 ∧ 同价。异城同价绝不去重（南昌 C35 535 vs 宜春 C35 535）。
"""
import csv
import json
import os
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")
G = r"D:\dsh\计价软件\out\信息价\_gate"
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
cur = con.cursor()

# ── ① 定义文件
md = """# 口径定义 · 景德镇材料数（2021-06）

> 立此文件的原因：`216/176` 曾被当成「种数」引用，而实际是「行数」；与 `194/191`（可用行/去重可用）不是同一口径。
> 引用任一数必须带本定义或本文件路径。

```
216 = 景德镇全部行（price_scope=CITY_市本级 ∧ price>0，含 usable=0 的 22 行）
176 = 216 − TITLE_p108 回填的 40 行（归属落地前的行数）
194 = 216 中 usable=1 的行数（22 行 usable=0）
213 = 216 按 (name, spec_key, unit, price) 去重后的行数
191 = 194 按 (name, spec_key, unit, price) 去重后的行数
```

## 去重判据（三条件缺一不可）

```
同城 ∧ 同名同规格(spec_key 相等) ∧ 同价  → 判「回填重复」，保留原表(p68)行，回填行只留 city_fix_note 溯源
```

本批命中的 3 对（去重后合并）：
`148301/149693`（非泵送砼 C15 496.35）、`148310/149694`（C20 518.89）、`148363/149698`（C50 670.98）。

## 必须**不去重**的反例（异城同价）

```
C35普通碎石砼 535.0：148329@南昌  ←→  148334@宜春    同价、不同城市 → 两行都保留
C40普通碎石砼 559.0：148338@南昌  ←→  148343@宜春    同价、不同城市 → 两行都保留
```
按「同价即重复」去重会砍掉南昌与宜春各一整档真价——**比不去重危险，因为结果看起来更干净**。

## 用途边界

- 覆盖率分子是「13 路 2,362 条材料行的命中行数」，**不经过上述任何一个数**；
- 216/194/191/213 只用于描述「景德镇池内材料规模」；
- `any_coverage 34.72%`、本市值可用 11.73%、省价待核实 7.58% 均不受这 3 行同价重复影响。
"""
p = os.path.join(G, "口径定义_景德镇材料数.md")
open(p, "w", encoding="utf-8", newline="\n").write(md)
print("-> %s" % p)

# 反例核对
for a, b in ((148329, 148334), (148338, 148343)):
    ra = cur.execute("select name,ifnull(spec_key,''),city,price from info_price where id=?", (a,)).fetchone()
    rb = cur.execute("select name,ifnull(spec_key,''),city,price from info_price where id=?", (b,)).fetchone()
    print("   反例 %s@%s=%s  ↔  %s@%s=%s  同价=%s 同城=%s" % (
        ra[0], ra[2], ra[3], rb[0], rb[2], rb[3], ra[3] == rb[3], ra[2] == rb[2]))

# ── ② 省价桶别名跨品目
prov = list(csv.DictReader(open(os.path.join(G, "province_over50_处置表.csv"), encoding="utf-8-sig")))
susp = [r for r in prov if r["处置"].startswith("匹配可疑")]
pairs = Counter((r["材料"], r["info_name"]) for r in susp)
out = os.path.join(G, "省价别名跨品目_清单.csv")
with open(out, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["池材料名", "命中信息价名", "行数", "处置", "说明"])
    for (nm, info), n in pairs.most_common():
        w.writerow([nm, info, n, "品目不同（进未匹配）", "别名两端非同一品目，不得互相取价"])
print("\n省价桶匹配可疑 %d 行，归并为 %d 对别名：" % (len(susp), len(pairs)))
for (nm, info), n in pairs.most_common(12):
    print("   %-24s ← %-22s ×%d" % (nm[:24], info[:22], n))
print("-> %s" % out)

# 剔除后省价偏差
def dev(mp, ip):
    return (ip - mp) / mp if mp else None

allprov = [r for r in prov]
kept = [r for r in prov if not r["处置"].startswith("匹配可疑")]
dv = [x for x in (dev(float(r["预算价"]), float(r["信息价"])) for r in kept) if x is not None]
if dv:
    s = sorted(dv)
    q = lambda t: round(s[min(len(s) - 1, int(len(s) * t))], 4)
    print("\n省价桶剔除 %d 行别名跨品目后（剩 %d 行）：中位 %.4f｜within20 %.4f｜over50 %.4f"
          % (len(susp), len(kept), q(0.5),
             round(sum(1 for x in dv if abs(x) <= 0.20) / len(dv), 4),
             round(sum(1 for x in dv if abs(x) > 0.50) / len(dv), 4)))
con.close()
