# -*- coding: utf-8 -*-
"""探查：2017 取费 CSV 结构 + 2004 序列费用文件家底 + 抽一个明文 GSP 看结构。"""
import os, glob, csv

OD = r"D:\dsh\计价软件\out"
BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库"

print("== 1) 2017 取费 CSV")
p17 = os.path.join(OD, "取费程序_江西2017.csv")
if os.path.exists(p17):
    with open(p17, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    print("   行数:", len(rows), " 列数:", len(rows[0]))
    print("   表头:", rows[0])
    for r in rows[1:4]:
        print("   样例:", r)
else:
    print("   不存在")

print("")
print("== 2) 定额库目录")
for d in sorted(os.listdir(BASE)):
    fp = os.path.join(BASE, d)
    if os.path.isdir(fp):
        n = sum(len(fs) for _, _, fs in os.walk(fp))
        print("   %-32s %d 文件" % (d, n))

print("")
print("== 3) 找 2004 序列目录与费用文件")
cands = [d for d in os.listdir(BASE) if "2004" in d]
print("   含 2004 的目录:", cands)
for c in cands:
    root = os.path.join(BASE, c)
    print("   ---", c)
    for sub in sorted(os.listdir(root))[:20]:
        sp = os.path.join(root, sub)
        if os.path.isdir(sp):
            n = sum(len(fs) for _, _, fs in os.walk(sp))
            print("      [D] %-30s %d 文件" % (sub, n))
        else:
            print("      [F] %-30s %d B" % (sub, os.path.getsize(sp)))

# 全库搜 费用/取费/费率 相关文件
print("")
print("== 4) 全 2004 树里费用类文件（按文件名关键词）")
kws = ("费用", "取费", "费率", "FY", "Fee")
hits = []
for root, dirs, files in os.walk(os.path.join(BASE, cands[0]) if cands else BASE):
    for f in files:
        if f.upper().endswith((".GSP", ".FY", ".XML", ".INI")) or any(k in f for k in kws):
            fp = os.path.join(root, f)
            hits.append((os.path.getsize(fp), fp))
hits.sort()
print("   命中:", len(hits))
for sz, fp in hits[:40]:
    print("   %9d B  %s" % (sz, fp.replace(BASE, "…")))
print("   …")
for sz, fp in hits[-10:]:
    print("   %9d B  %s" % (sz, fp.replace(BASE, "…")))
