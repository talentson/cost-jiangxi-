# -*- coding: utf-8 -*-
"""看已知明文：兴丰和园5#建筑.xls 表-01 列结构 + samples\\40# 目录内容。"""
import os
import sys
import importlib.util

_spec = importlib.util.spec_from_file_location(
    "xlsread", r"D:\dsh\计价软件\tools\136_xls_read.py")
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
read_xls = _mod.read_xls

XLS = r"D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上建筑.xls"
res = read_xls(XLS)
print("sheets:", list(res.keys()))
for nm, grid in res.items():
    print("")
    print("## %s  rows=%d" % (nm, len(grid)))
    for i, row in enumerate(grid[:12], 1):
        cells = [("" if v == "" else str(v)) for v in row]
        while cells and cells[-1] == "":
            cells.pop()
        print("  %2d | %s" % (i, " | ".join(c[:22] for c in cells[:12])))

print("")
print("== samples\\40#")
d = r"D:\dsh\计价软件\samples\40#"
if os.path.isdir(d):
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f)
        print("   %-52s %d B" % (f, os.path.getsize(p)))
else:
    print("   不存在")
