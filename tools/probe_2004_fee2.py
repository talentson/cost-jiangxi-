# -*- coding: utf-8 -*-
"""列 2004 序列「清单计价」「定额计价工料法」两目录下所有费用类文件（.DJ/.GSP/.FY/.XML），
并抽一个明文看结构。"""
import os

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额"

for sub in ("清单计价", "定额计价工料法"):
    root = os.path.join(BASE, sub)
    print("=" * 90)
    print("##", sub)
    n = 0
    byext = {}
    for dp, dns, fns in os.walk(root):
        for f in sorted(fns):
            ext = os.path.splitext(f)[1].upper()
            byext[ext] = byext.get(ext, 0) + 1
            n += 1
            rel = os.path.relpath(os.path.join(dp, f), root)
            print("   %8d B  %s" % (os.path.getsize(os.path.join(dp, f)), rel))
    print("   合计 %d 文件，按扩展名: %s" % (n, byext))

print("=" * 90)
print("## 抽一个 .DJ 看前 1500 字节")
for dp, dns, fns in os.walk(os.path.join(BASE, "清单计价")):
    for f in fns:
        if f.upper().endswith(".DJ"):
            p = os.path.join(dp, f)
            b = open(p, "rb").read()
            print("   ---", os.path.relpath(p, BASE), len(b), "B")
            print(b[:1500].decode("gbk", errors="replace"))
            raise SystemExit(0)
print("   .DJ 未找到")
