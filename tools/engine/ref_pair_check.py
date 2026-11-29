# -*- coding: utf-8 -*-
"""参考库口径核对：找出会污染指标/历史套法的可疑「清单-定额」配对。

只读核查，不改参考库：标记写入新表 ref_pair_flags，并出核对清单 MD。

判定（任一命中即标）：
- EXTREME_K   ：折算含量 >100 或 <0.0005（换算系数可疑）
- UNIT_MISMATCH：清单单位与定额单位量纲不同（m2/m3/m/t/块/座…）
- OUTLIER_PRICE：按 Σ(基价×折算含量) 反算的单价，超出同编码中位数 5 倍或绝对值 >10 万
"""
from __future__ import annotations

import datetime
import os
import re
import sqlite3
import statistics
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                   "docs", "reference", "参考库口径核对清单.md")

DIM = {"m2": "面积", "m²": "面积", "m3": "体积", "m³": "体积", "m": "长度", "km": "长度",
       "t": "质量", "kg": "质量", "块": "件", "个": "件", "座": "件", "套": "件", "台": "件",
       "根": "件", "株": "件", "棵": "件", "组": "件", "樘": "件", "处": "件"}


def dim(unit: str) -> str:
    u = (unit or "").strip().lower()
    u = re.sub(r"^(10|100|1000)\s*", "", u)
    return DIM.get(u, "其他")


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute("""
        SELECT r.清单编码, r.定额编号, r.定额名称, r.定额单位, ifnull(r.单位系数,1) AS k,
               ifnull(r.折算含量, r.含量) AS fk, q.基价, r.来源文件
        FROM bill_quota_ref_all r LEFT JOIN quota q ON q.编号 = r.定额编号
    """).fetchall()
    units = {c: u for c, u in con.execute("SELECT 项目编码, 计量单位 FROM std13_bill")}
    con.close()

    # 先按清单编码算单价
    price: dict[str, float] = {}
    for code, no, name, unit, k, fk, base, src in rows:
        try:
            price[code] = price.get(code, 0.0) + float(fk or 0) * float(base or 0)
        except (TypeError, ValueError):
            continue
    medians: dict[str, float] = {}
    buckets: dict[str, list] = {}
    for code, v in price.items():
        if v > 0:
            buckets.setdefault(code[:9], []).append(v)
    for key, vals in buckets.items():
        medians[key] = statistics.median(vals)

    flags = []
    for code, no, name, unit, k, fk, base, src in rows:
        reasons = []
        try:
            fkv = float(fk or 0)
        except (TypeError, ValueError):
            fkv = 0
        if fkv > 100 or (0 < fkv < 0.0005):
            reasons.append("EXTREME_K")
        cu, du = units.get(code, ""), unit or ""
        if cu and du and dim(cu) != "其他" and dim(du) != "其他" and dim(cu) != dim(du):
            reasons.append("UNIT_MISMATCH")
        v = price.get(code, 0.0)
        med = medians.get(code[:9], 0.0)
        if v > 100000 or (med and (v > med * 5 or (v > 0 and v < med / 5))):
            reasons.append("OUTLIER_PRICE")
        if reasons:
            flags.append((code, no, name or "", du, cu, fkv, base, v, round(med, 2),
                          ",".join(reasons), src or ""))

    out = sqlite3.connect(DB)
    try:
        out.execute("DROP TABLE IF EXISTS ref_pair_flags")
        out.execute("""CREATE TABLE ref_pair_flags(
            code TEXT, quota TEXT, quota_name TEXT, quota_unit TEXT, bill_unit TEXT,
            factor REAL, base REAL, unit_price REAL, median_price REAL,
            reasons TEXT, src TEXT)""")
        out.executemany("INSERT INTO ref_pair_flags VALUES (?,?,?,?,?,?,?,?,?,?,?)", flags)
        out.commit()
    finally:
        out.close()

    by_reason: dict[str, int] = {}
    for f in flags:
        for r in f[9].split(","):
            by_reason[r] = by_reason.get(r, 0) + 1
    codes = len({f[0] for f in flags})
    lines = ["# 参考库口径核对清单", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             f"- 参考库配对总数：**{len(rows)}**；可疑配对：**{len(flags)}**（涉及 {codes} 条清单）",
             "- 只读核查：不改参考库，标记写入 `ref_pair_flags`", "",
             "| 原因 | 命中数 | 含义 |", "|---|---|---|"]
    meaning = {"EXTREME_K": "折算含量>100 或 <0.0005，换算系数可疑",
               "UNIT_MISMATCH": "清单单位与定额单位量纲不同（如 m2 对 t）",
               "OUTLIER_PRICE": "反算单价超出同编码中位 5 倍或绝对值>10 万"}
    for r, n in sorted(by_reason.items(), key=lambda kv: -kv[1]):
        lines.append("| %s | %d | %s |" % (r, n, meaning.get(r, "")))
    lines += ["", "## 样例（按单价偏离排序）", "",
              "| 清单编码 | 定额 | 定额单位 | 清单单位 | 折算含量 | 基价 | 反算单价 | 中位 | 原因 |",
              "|---|---|---|---|---|---|---|---|---|"]
    for f in sorted(flags, key=lambda x: -abs((x[7] or 0) - (x[8] or 0)))[:15]:
        lines.append("| %s | %s %s | %s | %s | %.4g | %.2f | %.2f | %.2f | %s |"
                     % (f[0], f[1], (f[2] or "")[:10], f[3], f[4], f[5], f[6] or 0,
                        f[7], f[8], f[9]))
    lines += ["", "> 处置建议：EXTREME_K/UNIT_MISMATCH 回源工程核对「清单量 vs 定额单位」；",
              "> OUTLIER_PRICE 多为源表空缺量导致，核对后可从指标统计中排除（当前已按中位 5 倍修剪）。"]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    print("配对 %d｜可疑 %d｜清单 %d｜原因 %s" % (len(rows), len(flags), codes, by_reason))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
