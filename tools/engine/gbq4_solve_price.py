# -*- coding: utf-8 -*-
"""用「Σ(用量×单价)=基价」超定方程组最小二乘求解各人材机单价（只读 CSV，产物写 _recon）。"""
from __future__ import annotations

import collections
import csv
import sys

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
CSV = r"D:\dsh\计价软件\out\gbq4_quota_consum.csv"
OUT = r"D:\dsh\计价软件\_recon\gbq4_solve.txt"

rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
print("总行", len(rows))

items = collections.OrderedDict()
for r in rows:
    key = (r["册"], r["子目编号"])
    it = items.setdefault(key, {"base": float(r["基价"] or 0), "terms": []})
    it["terms"].append((int(r["人材机ID"]), float(r["消耗量"] or 0)))

ids = sorted({rid for it in items.values() for rid, _ in it["terms"]})
idx = {rid: i for i, rid in enumerate(ids)}
print("子目 %d，人材机 %d" % (len(items), len(ids)))

A, b = [], []
for key, it in items.items():
    if it["base"] <= 0:
        continue
    row = np.zeros(len(ids))
    ok = True
    for rid, q in it["terms"]:
        if q <= 0:
            ok = False
            break
        row[idx[rid]] += q
    if not ok:
        continue
    A.append(row)
    b.append(it["base"])
A = np.array(A)
b = np.array(b)
print("方程 %d × 未知 %d" % A.shape)

x, *_ = np.linalg.lstsq(A, b, rcond=None)

# 锚点校核：综合工日应约 85
anchor = {847785: "综合工日"}
lines = []
for rid, nm in anchor.items():
    if rid in idx:
        lines.append("  锚点 %s(%d) 解出单价 %.4f" % (nm, rid, x[idx[rid]]))

pred = A @ x
res = pred - b
rel = np.abs(res) / np.maximum(b, 1e-9)
lines.append("残差：|相对误差|<0.5%% 的方程 %d/%d (%.1f%%)"
             % ((rel < 0.005).sum(), len(b), 100.0 * (rel < 0.005).mean()))
lines.append("       <1%% %d (%.1f%%)；<5%% %d (%.1f%%)"
             % ((rel < 0.01).sum(), 100.0 * (rel < 0.01).mean(),
                (rel < 0.05).sum(), 100.0 * (rel < 0.05).mean()))
lines.append("负单价 %d 个，零单价 %d 个" % ((x < -1e-9).sum(), (np.abs(x) < 1e-9).sum()))

np.save(r"D:\dsh\计价软件\_recon\gbq4_price.npy", x)
with open(r"D:\dsh\计价软件\_recon\gbq4_price_ids.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["人材机ID", "解出单价"])
    for rid in ids:
        w.writerow([rid, round(float(x[idx[rid]]), 4)])

for s in lines:
    print(s)
open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("已写", OUT)
