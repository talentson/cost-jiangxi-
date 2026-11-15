# -*- coding: utf-8 -*-
"""GBQ4 Config/GBQ/Config.ini 结构（抽 2 个：JiangXi2004 与 JiangXi2017 各一）"""
import os, zipfile

BASE = r"D:\dsh\计价软件\samples\GBQ样本"
seen = {}
for f in sorted(os.listdir(BASE)):
    if not f.upper().endswith(".GBQ4"):
        continue
    p = os.path.join(BASE, f)
    with zipfile.ZipFile(p) as z:
        nm = [n for n in z.namelist() if n.lower() == "config/gbq/config.ini"]
        if not nm:
            continue
        t = z.read(nm[0]).decode("gbk", errors="replace")
    cid = [l for l in t.splitlines() if l.startswith("ClassificationID=")]
    v = cid[0].split("=", 1)[1] if cid else "?"
    if v not in seen:
        seen[v] = f
        print("=" * 76)
        print("%s  (%s)  %d B" % (f[:58], v, len(t)))
        print("-" * 76)
        for i, line in enumerate(t.splitlines()[:40]):
            print("%3d | %s" % (i, line))
print("")
print("看到的取值:", list(seen))
