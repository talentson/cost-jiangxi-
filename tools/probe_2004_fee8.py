# -*- coding: utf-8 -*-
"""核三件事：① 2017 CSV 的 __table 分布（是否含 Summary）② 2004 .DJ 空壳/可解析比
③ 2004 .ZYFY/.FY 记录数 + 两批是否需并抽。"""
import os, csv
from collections import Counter
from lxml import etree

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额"
OD = r"D:\dsh\计价软件\out"
NS = {"a": "attribute", "c": "collection", "o": "object"}

print("== 1) 2017 CSV 的 __table / __file 分布")
p17 = os.path.join(OD, "取费程序_江西2017.csv")
with open(p17, encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))
print("   行数:", len(rows))
print("   __table:", dict(Counter(r["__table"] for r in rows)))
print("   列:", list(rows[0].keys()))
files = sorted(set(r["__file"] for r in rows))
print("   文件数:", len(files))
print("   前 8:", files[:8])

print("")
print("== 2) 2004 .DJ 逐个解析")
dj = []
root = os.path.join(BASE, "清单计价")
for dp, dns, fns in os.walk(root):
    for f in fns:
        if f.upper().endswith(".DJ"):
            dj.append(os.path.join(dp, f))
ok, empty, bad = [], [], []
for p in sorted(dj):
    try:
        t = etree.parse(p)
        tabs = t.getroot().findall(".//o:Table", NS)
        n = sum(len(tb.findall("o:TableData/c:Records/o:Record", NS)) for tb in tabs)
        ok.append((p, len(tabs), n))
    except Exception as e:
        msg = str(e)
        if "empty" in msg.lower():
            empty.append((p, os.path.getsize(p)))
        else:
            bad.append((p, msg[:60]))
print("   .DJ 总数 %d | 可解析 %d | 空/空壳 %d | 其他失败 %d" % (len(dj), len(ok), len(empty), len(bad)))
print("   可解析的记录数合计:", sum(x[2] for x in ok))
for p, sz in empty[:5]:
    print("      空壳 %8d B  %s" % (sz, os.path.relpath(p, root)))
    print("        hex:", open(p, "rb").read(24).hex(" "))

print("")
print("== 3) 2004 .ZYFY/.FY 解析")
for sub in ("清单计价", "定额计价工料法"):
    r = os.path.join(BASE, sub, "费用文件")
    okz, badz, tot = 0, 0, 0
    for dp, dns, fns in os.walk(r):
        for f in fns:
            if os.path.splitext(f)[1].upper() in (".ZYFY", ".FY"):
                p = os.path.join(dp, f)
                try:
                    t = etree.parse(p)
                    tabs = t.getroot().findall(".//o:Table", NS)
                    n = sum(len(tb.findall("o:TableData/c:Records/o:Record", NS)) for tb in tabs)
                    okz += 1
                    tot += n
                except Exception:
                    badz += 1
    print("   %-14s 可解析 %d 失败 %d 记录合计 %d" % (sub, okz, badz, tot))
