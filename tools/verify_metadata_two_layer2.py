# -*- coding: utf-8 -*-
"""核 Chief 2026-11-08 的元数据两层结论：
GBQ4 归档注释 = 清单规范 + 定额库（口径真源）；ClassificationID 不是清单标准字段。
"""
import os, zipfile, re

BASE = r"D:\dsh\计价软件\samples\GBQ样本"


def dump_comment(name):
    p = os.path.join(BASE, name)
    if not os.path.exists(p):
        print("   !! 缺", name); return
    with zipfile.ZipFile(p) as z:
        cm = z.comment
        print("   --- %s  ZIP注释 %d B" % (name, len(cm)))
        t = cm.decode("gbk", errors="replace")
        for line in t.splitlines():
            if line.strip():
                print("      |", line.strip()[:180])


print("== 1) GBQ4 归档注释")
for n in ["19#楼室外钢梯.GBQ4", "市政工程测算.GBQ4", "控制价景德镇陶瓷大学19栋本科生公寓2.GBQ4"]:
    dump_comment(n)

print("")
print("== 2) GBQ6 Overview.ini 与 ClassificationID 出现位置")
for n in ["高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程 审定2021.6.GBQ6",
          "景德镇市第五人民医院传染病大楼（综合楼）-审核（土建）清单内1.GBQ6"]:
    p = os.path.join(BASE, n)
    if not os.path.exists(p):
        print("   !! 缺", n); continue
    print("   ---", n[:60])
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        print("     条目 %d：%s" % (len(names), names[:26]))
        for nm in names:
            if nm.lower().endswith(("overview.ini", "config.ini")):
                t = z.read(nm).decode("gbk", errors="replace")
                print("     [%s] %d B" % (nm, len(t)))
                for line in t.splitlines()[:26]:
                    if line.strip():
                        print("        |", line.strip()[:170])
        for nm in names:
            if nm.lower().endswith((".gsp", ".dat", ".zip", ".bin")):
                continue
            try:
                t = z.read(nm).decode("gbk", errors="replace")
            except Exception:
                continue
            for m in re.finditer("ClassificationID", t):
                s = max(0, m.start() - 100)
                frag = t[s:m.start() + 200].replace("\r", " ").replace("\n", " | ")
                print("     [%s] off≈%d: %s" % (nm, m.start(), frag[:260]))
                break
