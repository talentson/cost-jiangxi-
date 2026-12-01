# -*- coding: utf-8 -*-
"""合并「方程组解出单价」与「记录字段单价」，复算基价并输出最终消耗量数据集。"""
from __future__ import annotations

import collections
import csv
import sys

sys.stdout.reconfigure(encoding="utf-8")

SRC = r"D:\dsh\计价软件\out\gbq4_quota_consum.csv"
SOL = r"D:\dsh\计价软件\_recon\gbq4_price_book.csv"
DST = r"D:\dsh\计价软件\out\gbq4_quota_consum_final.csv"
REP = r"D:\dsh\计价软件\_recon\gbq4_final.txt"

sol = {}
for r in csv.DictReader(open(SOL, encoding="utf-8-sig")):
    if r.get("单价"):
        sol[(r["册"], int(r["人材机ID"]))] = float(r["单价"])

rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
print("输入行", len(rows))

out = []
stat = collections.Counter()
for r in rows:
    rid = int(r["人材机ID"])
    field_price = float(r["单价"] or 0)
    p = sol.get((r["册"], rid))
    # 字段单价优先（已与定额编制口径核对一致），缺失或异常时才用方程解
    if field_price and 0 < field_price <= 1e5:
        p = field_price
        stat["用字段单价"] += 1
    elif p is not None and 0 < p <= 1e5:
        stat["用方程单价"] += 1
    else:
        p = field_price
        stat["无单价"] += 1
    o = dict(r)
    o["单价"] = round(p, 4)
    out.append(o)

# 复算基价
grp = collections.OrderedDict()
for o in out:
    k = (o["册"], o["子目编号"])
    g = grp.setdefault(k, {"base": float(o["基价"] or 0), "sum": 0.0, "n": 0})
    g["n"] += 1
    # 类别 5 为未计价材料/主材，不计入定额基价
    if r.get("类别") in ("1", "2", "3"):
        g["sum"] += float(o["单价"]) * float(o["消耗量"] or 0)

ok = bad = skip = 0
bad_list = []
for (proj, code), g in grp.items():
    b = g["base"]
    if b <= 0:
        skip += 1
        continue
    if abs(g["sum"] - b) <= max(0.02, b * 0.005):
        ok += 1
    else:
        bad += 1
        if len(bad_list) < 10:
            bad_list.append((proj[:14], code, round(b, 2), round(g["sum"], 2), g["n"]))

print("单价来源：%s" % dict(stat))
print("基价复算：通过 %d / 偏差 %d / 无基价 %d（容差 0.5%%）" % (ok, bad, skip))
for s in bad_list:
    print("   %s %s 基价=%s 复算=%s 行数=%s" % s)

with open(DST, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(out)
print("已写出", DST, len(out), "行")

open(REP, "w", encoding="utf-8").write(
    "单价来源 %s\n通过 %d 偏差 %d 无基价 %d\n" % (dict(stat), ok, bad, skip))
