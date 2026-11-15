# -*- coding: utf-8 -*-
"""看期级硬错误率分布：按年汇总 vs 逐期超 0.5% 的期次。"""
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(WS, "out", "信息价", "_gate", "逐期隔离参数.csv")
rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))


def n(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


agg = {}
over = []
for r in rows:
    p = r["period"].strip()
    yr = p[:4]
    a = agg.setdefault(yr, [0, 0])
    a[0] += n(r["hard_error_rows"])
    a[1] += n(r["rows"])
    rate = 100.0 * n(r["hard_error_rows"]) / n(r["rows"]) if n(r["rows"]) else 0
    if rate > 0.5:
        over.append((p, rate, int(n(r["hard_error_rows"])), int(n(r["rows"]))))
print("按年汇总（硬错误/行数 = 率）：")
for yr in sorted(agg):
    h, t = agg[yr]
    print("  %s  %6d / %6d = %.3f%%" % (yr, h, t, 100.0 * h / t))
print("\n逐期率 > 0.5% 的期次：{0} 个".format(len(over)))
for p, rate, h, t in sorted(over):
    print("   %s  %.3f%%  (%d/%d)" % (p, rate, h, t))
