# -*- coding: utf-8 -*-
"""核实：GBQ4 归档注释 / GBQ6 Overview.ini 里的「清单规范」「定额库」「ClassificationID」
各自在哪个层级、是否同类字段。不写原件，只读。"""
import os, json, zipfile, re

OD = r"D:\dsh\计价软件\out"
meta = os.path.join(OD, "工程级口径元数据.json")
if os.path.exists(meta):
    d = json.load(open(meta, encoding="utf-8"))
    print("== 工程级口径元数据.json 类型:", type(d).__name__)
    if isinstance(d, dict):
        print("   顶层键:", list(d.keys())[:8], "…共", len(d))
        first = list(d.values())[0]
        print("   首条示例键:", list(first.keys()) if isinstance(first, dict) else type(first).__name__)
        # 统计字段出现
        if isinstance(first, dict):
            from collections import Counter
            cnt = Counter()
            for v in d.values():
                if isinstance(v, dict):
                    for k in v.keys():
                        cnt[k] += 1
            print("   字段出现次数:", dict(cnt))
    elif isinstance(d, list):
        print("   条数:", len(d), "首条键:", list(d[0].keys()) if d and isinstance(d[0], dict) else "")

# 直接读 2 个 GBQ4 + 1 个 GBQ6 原始注释
BASE = r"D:\Program Files\Glodon\GCCP\7.0-X64"
samples = []
for root, dirs, files in os.walk(BASE):
    for f in files:
        if f.upper().endswith(".GBQ4"):
            samples.append(os.path.join(root, f))
    if len(samples) >= 2:
        break
print("")
print("== GBQ4 样本:", len(samples))
for p in samples[:2]:
    print("   ---", os.path.basename(p))
    with zipfile.ZipFile(p) as z:
        cm = z.comment
        print("   ZIP 归档注释 %d B:" % len(cm))
        txt = cm.decode("gbk", errors="replace")
        for line in txt.splitlines()[:40]:
            print("     |", line)

# GBQ6：找 Overview.ini 与含 ClassificationID 的节
s6 = []
for root, dirs, files in os.walk(BASE):
    for f in files:
        if f.upper().endswith(".GBQ6"):
            s6.append(os.path.join(root, f))
    if len(s6) >= 1:
        break
print("")
print("== GBQ6 样本:", len(s6))
for p in s6[:1]:
    print("   ---", os.path.basename(p))
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        ov = [n for n in names if n.endswith("Overview.ini")]
        print("   Overview.ini:", ov)
        for o in ov:
            t = z.read(o).decode("gbk", errors="replace")
            print("     %d B" % len(t))
            for line in t.splitlines()[:30]:
                print("     |", line)
        # 找 ClassificationID 出现处
        for n in names:
            if n.endswith(".ini") or n.endswith(".json") or n.endswith(".xml"):
                try:
                    t = z.read(n).decode("gbk", errors="replace")
                except Exception:
                    continue
                if "ClassificationID" in t:
                    idx = t.find("ClassificationID")
                    print("   [%s] 命中 ClassificationID 偏移 %d:" % (n, idx))
                    print("     ", t[max(0, idx - 120):idx + 160].replace("\r", " ").replace("\n", " | "))
