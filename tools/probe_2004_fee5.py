# -*- coding: utf-8 -*-
"""核 2004 费用文件全貌：文件名含「费用」的路径、.FY 是否二进制、.DJ 可解析数、2017 fee_plain 构成。"""
import os, glob
from collections import Counter

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库"
OD = r"D:\dsh\计价软件\out"

print("== 1) 2004 序列：文件名含「费用」或目录名含「费用/单价构成/费率」")
root = os.path.join(BASE, "江西2004序列定额")
for dp, dns, fns in os.walk(root):
    rel = os.path.relpath(dp, root)
    if any(k in rel for k in ("费用", "单价构成", "费率")):
        for f in sorted(fns):
            print("   %8d B  %s" % (os.path.getsize(os.path.join(dp, f)), os.path.join(rel, f)))

print("")
print("== 2) 2004 .FY 文件头（判是否二进制）")
for dp, dns, fns in os.walk(root):
    for f in sorted(fns):
        if f.upper().endswith(".FY"):
            p = os.path.join(dp, f)
            b = open(p, "rb").read(64)
            print("   %8d B  %-46s hex=%s" % (
                os.path.getsize(p), os.path.relpath(p, root), b[:12].hex(" ")))
            print("        head:", b[:48].decode("gbk", errors="replace").replace("\n", " "))

print("")
print("== 3) 2004 .DJ 可解析性抽测（92 个全试）")
from lxml import etree
NS = {"a": "attribute", "c": "collection", "o": "object"}
dj = []
for dp, dns, fns in os.walk(os.path.join(root, "清单计价")):
    for f in fns:
        if f.upper().endswith(".DJ"):
            dj.append(os.path.join(dp, f))
print("   .DJ 总数:", len(dj))
oke, bad, tabcnt = 0, [], Counter()
for p in dj:
    try:
        t = etree.parse(p)
        oke += 1
        for tb in t.getroot().findall(".//o:Table", NS):
            tabcnt[tb.findtext("o:TableSchema/a:Name", default="", namespaces=NS)] += 1
    except Exception as e:
        bad.append((os.path.basename(p), str(e)[:60]))
print("   可解析:", oke, " 失败:", len(bad))
for b in bad[:5]:
    print("      BAD", b)
print("   表名分布:", dict(tabcnt.most_common(10)))

print("")
print("== 4) 2017 fee_plain 构成（反推 134 从哪来）")
for d in ("fee_plain", "fee_plain2"):
    p = os.path.join(OD, d)
    if os.path.isdir(p):
        fs = os.listdir(p)
        print("   %s: %d 文件" % (d, len(fs)))
        ext = Counter(os.path.splitext(f)[1].upper() for f in fs)
        print("      扩展名:", dict(ext))
        for f in sorted(fs)[:6]:
            print("      ", f)
    else:
        print("   %s: 不存在" % d)
