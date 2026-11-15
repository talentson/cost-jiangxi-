# -*- coding: utf-8 -*-
"""清点数据侧 out\\real 下仍带旧结论（混口径/少计/自相矛盾）的产物，并列出归档目录现状。"""
import os, re

OUT = r"D:\dsh\计价软件\out\real"
pats = ["混口径", "少计", "自相矛盾", "实质性金额错误", "系统缺陷"]
print("== out\\real 顶层")
for f in sorted(os.listdir(OUT)):
    p = os.path.join(OUT, f)
    if os.path.isdir(p):
        n = sum(len(fs) for _, _, fs in os.walk(p))
        print("   [DIR ] %-42s %d 文件" % (f, n))
    else:
        print("   [FILE] %-42s %d B" % (f, os.path.getsize(p)))

print("")
print("== 文件名/文本命中旧结论的文件")
for f in sorted(os.listdir(OUT)):
    p = os.path.join(OUT, f)
    if not os.path.isfile(p):
        continue
    hits = [k for k in pats if k in f]
    try:
        t = open(p, encoding="utf-8", errors="ignore").read()
        body = [k for k in pats if k in t]
    except Exception:
        body = []
    if hits or body:
        print("   %-46s 名命中=%s 文命中=%s" % (f, hits, body[:4]))

print("")
print("== 归档目录")
arc = os.path.join(OUT, "_已更正_混口径_20261110")
print("   存在:", os.path.isdir(arc))
if os.path.isdir(arc):
    for f in sorted(os.listdir(arc)):
        print("     ", f)
