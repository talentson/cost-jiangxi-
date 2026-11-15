# -*- coding: utf-8 -*-
"""① 写 16 个 .gcs 的 YS95 头清单 CSV；② 看 samples\\40# 有无已知明文可对。"""
import os
import csv

ROOT = r"D:\dsh\计价软件"
SJMS = r"D:\工作\sjms2010"
OUT = os.path.join(ROOT, "out", "real_xingfeng")

files = []
for dp, dns, fns in os.walk(SJMS):
    for f in fns:
        if f.lower().endswith(".gcs"):
            files.append(os.path.join(dp, f))

rows = []
for p in sorted(files):
    b = open(p, "rb").read(40)
    ln = b[0]
    ver = b[1:1 + ln].decode("ascii", errors="replace")
    rows.append({"文件": os.path.relpath(p, SJMS), "字节": os.path.getsize(p),
                 "长度字节": ln, "版本串": ver,
                 "头hex前8": b[:8].hex(" "),
                 "族": "YS95" if ver.startswith("SJMS-YS95-") else "其他"})
pc = os.path.join(OUT, "YS95_容器头清单.csv")
with open(pc, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print("头清单 ->", pc, len(rows), "个")
print("族分布:", {r["族"] for r in rows}, " 版本:", {r["版本串"] for r in rows})

d = os.path.join(ROOT, "samples", "40#")
print("")
print("== samples\\40#")
if os.path.isdir(d):
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f)
        print("   %-58s %d B" % (f, os.path.getsize(p) if os.path.isfile(p) else 0))
else:
    print("   不存在")
