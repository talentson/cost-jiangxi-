# -*- coding: utf-8 -*-
"""导出 GBQ4 全部 16 册的人材机库（编号/名称/单位/单价），供人工单价与材料价核价使用。"""
from __future__ import annotations

import csv
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

spec = importlib.util.spec_from_file_location("pq", os.path.join(os.path.dirname(__file__), "gbq4_parse_quota.py"))
pq = importlib.util.module_from_spec(spec)
sys.modules["pq"] = pq
spec.loader.exec_module(pq)

BASE = pq.BASE
OUT = r"D:\dsh\计价软件\out\gbq4_resources.csv"

rows = []
books = 0
for y in sorted(os.listdir(BASE)):
    yd = os.path.join(BASE, y)
    if not os.path.isdir(yd):
        continue
    for cat in sorted(os.listdir(yd)):
        cd = os.path.join(yd, cat)
        if not os.path.isdir(cd):
            continue
        for bk in sorted(os.listdir(cd)):
            sub = os.path.join(cd, bk, "数据")
            idx_f = os.path.join(sub, "人材机索引1.Index")
            dat_f = os.path.join(sub, "人材机数据1.dat")
            if not (os.path.exists(idx_f) and os.path.exists(dat_f)):
                continue
            books += 1
            tag = y + " / " + bk
            ri = pq.parse_rencai_index(idx_f)
            dat = open(dat_f, "rb").read()
            n = 0
            for k, (rid, code, off) in enumerate(ri):
                end = ri[k + 1][2] if k + 1 < len(ri) else len(dat)
                rec = pq.parse_res_rec(dat[off:end])
                if not rec:
                    continue
                name, unit, price = rec
                rows.append((tag, rid, code, name, unit,
                             "" if price is None else round(price, 4)))
                n += 1
            print("%-58s 人材机 %5d / 索引 %5d" % (tag[:56], n, len(ri)))

with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["册", "人材机ID", "人材机编号", "名称", "单位", "单价"])
    w.writerows(rows)

print("\n册数 %d，人材机条目 %d" % (books, len(rows)))
print("已写出", OUT)
