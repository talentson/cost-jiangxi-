# -*- coding: utf-8 -*-
"""读 CSV 两列：核对 2023–26 与 2021 的 hard_pct / hard_pct_ex_note / note_misread 率。"""
import collections
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(WS, "out", "信息价", "_gate", "逐期隔离与推断.csv")
rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))


def n(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


agg = collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, 0.0])
# rows, hard, hard_ex_note, note_misread, unusable
for r in rows:
    y = r["period"][:4]
    a = agg[y]
    a[0] += n(r["rows"])
    a[1] += n(r["hard_error_rows"])
    a[2] += n(r.get("hard_pct_ex_note"))  # 已在 CSV 内按行率，仅作参考不加总
    a[3] += n(r.get("note_misread_rows"))
    a[4] += n(r["unusable"])
print("年  行数     硬错误  硬错率%   注记误取 注记%    不可用  不可用%")
for y in sorted(agg):
    t, h, _hx, nm, un = agg[y]
    print("%s %7.0f %7.0f %8.3f%% %8.0f %7.3f%% %8.0f %8.3f%%"
          % (y, t, h, 100 * h / t, nm, 100 * nm / t, un, 100 * un / t))
print()
stat = collections.Counter(r.get("status") for r in rows)
print("CSV status 分布：", dict(stat))
for y in ("2021", "2023", "2024", "2025", "2026"):
    ss = {r.get("status") for r in rows if r["period"].startswith(y)}
    print("  %s 期数 %d 状态 %s" % (y, len([r for r in rows if r["period"].startswith(y)]), ss))
print()
print("2021-06 行：", {k: v for k, v in rows[[i for i, r in enumerate(rows)
                                                if r["period"] == "2021-06"][0]].items()
                        if k in ("rows", "hard_error_rows", "hard_pct", "hard_pct_ex_note",
                                 "note_misread_rows", "unusable", "unusable_pct",
                                 "pool_rows", "pool_unusable", "status")})
