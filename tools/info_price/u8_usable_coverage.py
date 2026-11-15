# -*- coding: utf-8 -*-
"""在 v3 逐行基线上重算偏差分布与「可用覆盖」（旧 25.06% 的分子来自 v2，已作废）。

输入：out\\信息价\\_gate\\覆盖率v3_逐行分解.csv（每行带 hit_scope / market_price / info_price / keeps_R3）
输出：out\\信息价\\_gate\\可用覆盖_v3_重算.json
口径（与 check_price_coverage_caliber.py 一致）：
    可用覆盖 = city_hit/total + province_hit/total × within20(province)
    within20 = |(项目单价 − 信息价)/信息价| ≤ 0.20 的占比
"""
import csv
import json
import os
import statistics
import sys
from decimal import Decimal

sys.stdout.reconfigure(encoding="utf-8")
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
SRC = os.path.join(GATE, "覆盖率v3_逐行分解.csv")

rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
print("分解件行数 =", len(rows))

kept = [r for r in rows if r["hit_scope"] in ("CITY", "PROV") and str(r["keeps_R3"]) == "1"]
city = [r for r in kept if r["hit_scope"] == "CITY"]
prov = [r for r in kept if r["hit_scope"] == "PROV"]
total = len({(r["project"], r["name"], r["unit"], r["market_price"]) for r in rows}) or 1
total_rows = len(rows)


def dev(r):
    """价差率定义（写死，勿改）：dev = (信息价 − 预算价) / 预算价。
    分母是**预算价/market_price**，与表-05 价差列同口径；用信息价当分母会改变 over50 判定方向。"""
    mp, ip = float(r["market_price"]), float(r["info_price"])
    return (ip - mp) / mp if mp else None


dc = [x for x in (dev(r) for r in city) if x is not None]
dp = [x for x in (dev(r) for r in prov) if x is not None]


def dist(v):
    if not v:
        return dict(n=0)
    s = sorted(v)

    def q(p):
        return round(s[min(len(s) - 1, int(len(s) * p))], 4)

    return dict(n=len(v), median=q(0.5), p10=q(0.1), p90=q(0.9),
                within5=round(sum(1 for x in v if abs(x) <= 0.05) / len(v), 4),
                within20=round(sum(1 for x in v if abs(x) <= 0.20) / len(v), 4),
                over50=round(sum(1 for x in v if abs(x) > 0.50) / len(v), 4))


Dc, Dp = dist(dc), dist(dp)
n_tot = total_rows
usable = len(city) / n_tot + len(prov) / n_tot * (Dp.get("within20") or 0)
out = {
    "基线": "v3（CITY_市本级 + 排除 UNKNOWN/usable=0 + 出处 + 短名）",
    "总行数": n_tot,
    "命中": {"city": len(city), "province": len(prov),
             "any_coverage": round((len(city) + len(prov)) / n_tot, 4)},
    "偏差_city": Dc, "偏差_province": Dp,
    "可用覆盖": round(usable, 4),
    "公式": "city/total + province/total × within20(province)",
    "价差率公式": "dev = (info_price − market_price) / market_price（分母=预算价，与表-05 价差列同口径）",
    "拆档": {"可直接用": round(len(city) / n_tot, 4),
             "待核实参考": round(len(prov) / n_tot * (Dp.get("within20") or 0), 4),
             "需另取价": round(1 - usable, 4)},
    "旧值": {"25.06%": "作废：分子来自 v2 的 379/471（无逐行产物）",
             "36.0%/35.99%": "作废：无逐行产物，不得作基准"},
}
p = os.path.join(GATE, "可用覆盖_v3_重算.json")
json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

print("命中 city=%d prov=%d  总行=%d  any=%.2f%%" % (len(city), len(prov), n_tot,
                                                     100.0 * (len(city) + len(prov)) / n_tot))
print("偏差 city    :", Dc)
print("偏差 province:", Dp)
print("可用覆盖 = %.4f（可直接用 %.4f ＋ 待核实参考 %.4f）"
      % (usable, len(city) / n_tot, len(prov) / n_tot * (Dp.get("within20") or 0)))
print("需另取价 = %.4f" % (1 - usable))
print("-> %s" % p)
