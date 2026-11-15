# -*- coding: utf-8 -*-
"""① 数 2004 两目录的 .DJ/.FY 费用文件（核 Chief 的 69+65=134）
② 找生成 取费程序_江西2017.csv 的脚本 ③ 抽一个 .DJ 看是否明文 XML。"""
import os, re

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额"
ROOT = r"D:\dsh\计价软件"

print("== 1) 费用文件计数（.DJ / .FY）")
tot = {}
for sub in ("清单计价", "定额计价工料法"):
    root = os.path.join(BASE, sub)
    dj, fy, other = [], [], []
    for dp, dns, fns in os.walk(root):
        for f in fns:
            ext = os.path.splitext(f)[1].upper()
            p = os.path.join(dp, f)
            if ext == ".DJ":
                dj.append(p)
            elif ext == ".FY":
                fy.append(p)
    tot[sub] = (dj, fy)
    print("   %-14s .DJ=%-4d .FY=%-3d" % (sub, len(dj), len(fy)))
    # 按第二层目录（专业/口径分支）统计
    from collections import Counter
    cc = Counter()
    for p in dj:
        rel = os.path.relpath(p, root).split(os.sep)
        cc["\\".join(rel[:3])] += 1
    for k, v in cc.most_common():
        print("      %-58s %d" % (k, v))

print("")
print("== 2) 找生成 2017 取费 CSV 的脚本")
for fn in sorted(os.listdir(os.path.join(ROOT, "tools"))):
    if not fn.endswith(".py"):
        continue
    src = open(os.path.join(ROOT, "tools", fn), encoding="utf-8", errors="replace").read()
    if "取费程序_江西2017" in src or ("RateDetail" in src and ".DJ" in src):
        print("   ", fn, " ->", [l.strip() for l in src.splitlines()
                                 if "取费程序_江西2017" in l][:3])

print("")
print("== 3) 抽 .DJ 看结构")
p = tot["清单计价"][0][0]
print("   ---", os.path.relpath(p, BASE), os.path.getsize(p), "B")
b = open(p, "rb").read()
print("   头部 hex:", b[:16].hex(" "))
print("   前 1200 字节(GBK):")
print(b[:1200].decode("gbk", errors="replace"))
