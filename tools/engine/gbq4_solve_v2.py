# -*- coding: utf-8 -*-
"""按册求解人材机单价：Σ(用量×单价)=基价，每册独立最小二乘，未知数超限的册跳过。

输出 _recon/gbq4_price_book.csv（册, 人材机ID, 单价, 方程数, 残差中位数）
"""
from __future__ import annotations

import collections
import csv
import sys

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")

SRC = r"D:\dsh\计价软件\out\gbq4_quota_consum.csv"
OUT = r"D:\dsh\计价软件\_recon\gbq4_price_book.csv"
LOG = r"D:\dsh\计价软件\_recon\gbq4_solve_book.txt"
MAXN = 7000          # 单册未知数上限
MIN_OCC = 1          # 材料最少出现次数（须为 1，否则方程缺项）

rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
print("总行", len(rows))

# 按册聚合子目
books = collections.OrderedDict()
for r in rows:
    bk = r["册"]
    b = books.setdefault(bk, collections.OrderedDict())
    key = r["子目编号"]
    it = b.setdefault(key, {"base": float(r["基价"] or 0), "terms": []})
    q = float(r["消耗量"] or 0)
    if q > 0:
        it["terms"].append((int(r["人材机ID"]), q))
print("册数", len(books))

lines = []
out_rows = []
for bk, items in books.items():
    occ = collections.Counter()
    eqs = []
    for it in items.values():
        if it["base"] <= 0 or not it["terms"]:
            continue
        eqs.append(it)
        for rid, _ in it["terms"]:
            occ[rid] += 1
    keep = {rid for rid, c in occ.items() if c >= MIN_OCC}
    if not keep or len(keep) > MAXN or len(eqs) < 20:
        lines.append("  %-58s 跳过（未知 %d / 方程 %d）" % (bk[:56], len(keep), len(eqs)))
        continue
    ids = sorted(keep)
    idx = {rid: i for i, rid in enumerate(ids)}
    A = np.zeros((len(eqs), len(ids)))
    bl = np.zeros(len(eqs))
    for k, it in enumerate(eqs):
        bl[k] = it["base"]
        for rid, q in it["terms"]:
            j = idx.get(rid)
            if j is not None:
                A[k, j] += q
    x, *_ = np.linalg.lstsq(A, bl, rcond=None)
    pred = A @ x
    rel = np.abs(pred - bl) / np.maximum(np.abs(bl), 1e-9)
    med = float(np.median(rel))
    good = float((rel < 0.005).mean())
    lines.append("  %-58s 未知 %5d / 方程 %5d | 中位残差 %.4f%% | <0.5%% 占 %.1f%%"
                 % (bk[:56], len(ids), len(eqs), med * 100, good * 100))
    for rid in ids:
        v = float(x[idx[rid]])
        out_rows.append((bk, rid, round(v, 4) if 0 < v < 1e5 else None))

with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["册", "人材机ID", "单价"])
    for bk, rid, v in out_rows:
        w.writerow([bk, rid, "" if v is None else v])

txt = "\n".join(lines)
print(txt)
print("可用单价 %d 条" % sum(1 for _, _, v in out_rows if v is not None))
open(LOG, "w", encoding="utf-8").write(txt + "\n")
print("已写", OUT)
