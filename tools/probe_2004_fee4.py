# -*- coding: utf-8 -*-
"""核账：2004 与 2017 两序列的费用文件数与目录构成；找 2017 取费 CSV 的来源脚本。"""
import os
from collections import Counter

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库"
ROOT = r"D:\dsh\计价软件"

for seq in ("江西2004序列定额", "江西2017序列定额"):
    print("=" * 88)
    print("##", seq)
    for sub in ("清单计价", "定额计价工料法"):
        root = os.path.join(BASE, seq, sub)
        if not os.path.isdir(root):
            print("   %-14s 目录不存在" % sub)
            continue
        ext = Counter()
        for dp, dns, fns in os.walk(root):
            for f in fns:
                ext[os.path.splitext(f)[1].upper()] += 1
        n = sum(ext.values())
        print("   %-14s 共 %-4d 文件  %s" % (sub, n, dict(ext.most_common())))

print("")
print("== 2004 工料法目录树（前两层）")
root = os.path.join(BASE, "江西2004序列定额", "定额计价工料法")
for dp, dns, fns in os.walk(root):
    rel = os.path.relpath(dp, root)
    depth = 0 if rel == "." else rel.count(os.sep) + 1
    if depth > 2:
        continue
    print("   [D] %-52s %d 文件" % (rel, len(fns)))
    if depth == 2:
        for f in sorted(fns)[:12]:
            print("        %-46s %d B" % (f, os.path.getsize(os.path.join(dp, f))))

print("")
print("== 2004 清单计价 .DJ 全清单（按目录分组）")
root2 = os.path.join(BASE, "江西2004序列定额", "清单计价")
cc = Counter()
for dp, dns, fns in os.walk(root2):
    for f in fns:
        if f.upper().endswith(".DJ"):
            cc[os.path.relpath(dp, root2)] += 1
for k, v in sorted(cc.items()):
    print("   %-62s %d" % (k, v))
print("   合计 .DJ =", sum(cc.values()))

print("")
print("== tools 下引用「取费程序」的脚本")
for base2 in (os.path.join(ROOT, "tools"), os.path.join(ROOT, "tools", "engine")):
    if not os.path.isdir(base2):
        continue
    for fn in sorted(os.listdir(base2)):
        if not fn.endswith(".py"):
            continue
        src = open(os.path.join(base2, fn), encoding="utf-8", errors="replace").read()
        if "取费程序" in src:
            print("   %-44s 行数=%d" % (fn, src.count("取费程序")))
