# -*- coding: utf-8 -*-
"""清理泄漏的假交付件：out 下内容与 gen 合成样例相同的「电子标书_*.xml」。

判定：sha256 等于 out\\jx_interface\\gen\\2017一般.xml 或 2024一般.xml，
文件名以「电子标书_」开头、且**不含「演示合成」**（--demo 显式产物保留）。
"""
import hashlib
import os

WS = r"D:\dsh\计价软件"
GEN = os.path.join(WS, "out", "jx_interface", "gen")
REF = {}
for name in ("2017一般.xml", "2024一般.xml"):
    p = os.path.join(GEN, name)
    if os.path.exists(p):
        REF[hashlib.sha256(open(p, "rb").read()).hexdigest()] = name
print("ref:", REF)

hits = []
for root, dirs, files in os.walk(os.path.join(WS, "out")):
    if os.path.abspath(root).startswith(os.path.abspath(GEN)):
        continue
    for fn in files:
        if not (fn.startswith("电子标书_") and fn.endswith(".xml")):
            continue
        if "演示合成" in fn:
            continue
        p = os.path.join(root, fn)
        h = hashlib.sha256(open(p, "rb").read()).hexdigest()
        if h in REF:
            hits.append((p, REF[h], os.path.getsize(p)))
print("found fake:", len(hits))
for p, src, n in hits:
    print("  %d B  %s  (== %s)" % (n, p, src))
    os.remove(p)
    print("  DELETED", p)
print("done, deleted=%d" % len(hits))
