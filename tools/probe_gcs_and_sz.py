# -*- coding: utf-8 -*-
"""探查：.gcs 工程文件家底、既有 .gcs 解析产物、sz2006 .des 消耗量产物。"""
import os, glob, csv

ROOT = r"D:\dsh\计价软件"
SJMS = r"D:\工作\sjms2010"
RE = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re"

print("== 1) sjms2010 顶层")
if os.path.isdir(SJMS):
    for d in sorted(os.listdir(SJMS))[:20]:
        p = os.path.join(SJMS, d)
        print("   %-24s %s" % (d, "DIR" if os.path.isdir(p) else "%d B" % os.path.getsize(p)))

print("")
print("== 2) .gcs 文件（前 40 + 计数）")
gcs = []
for dp, dns, fns in os.walk(SJMS):
    for f in fns:
        if f.lower().endswith(".gcs"):
            gcs.append(os.path.join(dp, f))
print("   总数:", len(gcs))
for p in gcs[:40]:
    print("   %9d B  %s" % (os.path.getsize(p), p.replace(SJMS, "…")))
# 找 40#
print("   含 40 的文件名:", [os.path.basename(p) for p in gcs if "40" in os.path.basename(p)][:10])

print("")
print("== 3) 工作区里 .gcs 相关脚本/产物")
hits = []
for dp, dns, fns in os.walk(os.path.join(ROOT, "tools")):
    for f in fns:
        if "gcs" in f.lower():
            hits.append(os.path.join(dp, f))
for dp, dns, fns in os.walk(os.path.join(ROOT, "out")):
    for f in fns:
        if "gcs" in f.lower():
            hits.append(os.path.join(dp, f))
for p in hits[:40]:
    print("   ", p.replace(ROOT, "…"))

print("")
print("== 4) sjms-re 目录结构")
if os.path.isdir(RE):
    for d in sorted(os.listdir(RE))[:25]:
        p = os.path.join(RE, d)
        if os.path.isdir(p):
            n = sum(len(fs) for _, _, fs in os.walk(p))
            print("   [D] %-30s %d 文件" % (d, n))
        else:
            print("   [F] %-30s %d B" % (d, os.path.getsize(p)))
else:
    print("   不存在:", RE)

print("")
print("== 5) sz2006 消耗量相关 CSV")
for base in (RE, os.path.join(ROOT, "out")):
    if not os.path.isdir(base):
        continue
    for dp, dns, fns in os.walk(base):
        for f in fns:
            if f.endswith(".csv") and any(k in f for k in ("sz", "消耗量", "市政")):
                p = os.path.join(dp, f)
                print("   %9d B  %s" % (os.path.getsize(p), p.replace(ROOT, "…")[:120]))
