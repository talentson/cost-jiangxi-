# -*- coding: utf-8 -*-
"""2004 序列费用文件类型判定：.DJ / .ZYFY / .FY / 费用项字典.GSP 的头部与计数。"""
import os
from collections import Counter

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额"

groups = {"清单计价": [], "定额计价工料法": []}
for sub in groups:
    root = os.path.join(BASE, sub)
    for dp, dns, fns in os.walk(root):
        for f in fns:
            groups[sub].append(os.path.join(dp, f))

print("== 按扩展名计数")
for sub, ps in groups.items():
    ext = Counter(os.path.splitext(p)[1].upper() for p in ps)
    print("   %-14s 共%-4d %s" % (sub, len(ps), dict(ext.most_common())))

print("")
print("== 费用相关扩展名的头部判定")
targets = (".DJ", ".ZYFY", ".FY", ".GSP")
seen = set()
for sub, ps in groups.items():
    for p in sorted(ps):
        ext = os.path.splitext(p)[1].upper()
        if ext not in targets:
            continue
        key = (sub, ext)
        if key in seen:
            continue
        seen.add(key)
        b = open(p, "rb").read(48)
        isxml = b.lstrip()[:5] in (b"<?xml", b"<GSPM")
        print("   [%s%s] %-52s %7d B" % (
            sub, ext, os.path.relpath(p, os.path.join(BASE, sub)), os.path.getsize(p)))
        print("        hex:", b[:16].hex(" "))
        print("        明文XML:", isxml, "| head:", b[:40].decode("gbk", errors="replace").replace("\n", " "))

print("")
print("== .ZYFY 计数（一般/简易 × 13清单04定额/常规）")
for sub, ps in groups.items():
    for ext in (".ZYFY", ".FY"):
        zs = [p for p in ps if os.path.splitext(p)[1].upper() == ext]
        if not zs:
            continue
        cc = Counter()
        for p in zs:
            rel = os.path.relpath(p, os.path.join(BASE, sub)).split(os.sep)
            cc["\\".join(rel[:2])] += 1
        print("   %-14s %-6s 共%-3d %s" % (sub, ext, len(zs), dict(cc.most_common())))
