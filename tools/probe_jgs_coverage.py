# -*- coding: utf-8 -*-
"""在 28 个 .jgs 里搜目标材料编码/名称，判断「价源里到底有没有」。"""
import os
import re
import struct

SJMS = r"D:\工作\sjms2010"
TARGETS = ["01010211", "01030713", "02090101", "03130913", "02310119", "03010942"]

jgs = []
for dp, dns, fns in os.walk(SJMS):
    for f in fns:
        if f.lower().endswith(".jgs"):
            jgs.append(os.path.join(dp, f))
print("jgs 数:", len(jgs))

print("")
for code in TARGETS:
    found = []
    b_code = code.encode("ascii")
    for p in jgs:
        data = open(p, "rb").read()
        idx = data.find(b_code)
        if idx >= 0:
            # 附近找可见串与 double
            ctx = data[max(0, idx - 20):idx + 60]
            strs = re.findall(rb"[\x20-\x7e\xa1-\xfe]{4,}", ctx)
            dbls = []
            for off in range(max(0, idx - 40), min(len(data) - 8, idx + 80)):
                v = struct.unpack_from("<d", data, off)[0]
                if v == v and 0 < abs(v) < 1e6 and abs(v - round(v, 4)) < 1e-9:
                    dbls.append((off - idx, round(v, 4)))
            found.append((os.path.relpath(p, SJMS), idx, [s.decode("gbk", "ignore") for s in strs][:3],
                          dbls[:6]))
    print("编码 %s：命中 %d 个文件" % (code, len(found)))
    for f in found[:3]:
        print("   %-52s off=%-8d strs=%s dbl=%s" % (f[0][-50:], f[1], f[2], f[3]))

print("")
print("== 名称检索（钢筋 HRB400 / 镀锌铁丝）")
for kw in ("钢筋", "镀锌铁丝", "塑料薄膜"):
    b = kw.encode("gbk")
    hits = []
    for p in jgs:
        data = open(p, "rb").read()
        n = data.count(b)
        if n:
            hits.append((os.path.relpath(p, SJMS), n))
    print("  %s：命中 %d 文件，前 5 %s" % (kw, len(hits), hits[:5]))
