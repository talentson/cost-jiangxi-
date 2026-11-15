# -*- coding: utf-8 -*-
"""验证 .jgs 记录：行距 524、内部码/名称/单位/两个 double 价格。"""
import os
import struct
import re

P = r"D:\工作\sjms2010\sz2006\市政价格信息[南昌2011-01].jgs"
data = open(P, "rb").read()
print("大小:", len(data), " /524 = %.1f 条" % (len(data) / 524.0))

kw = "镀锌铁丝".encode("gbk")
idxs = [m.start() for m in re.finditer(re.escape(kw), data)]
print("命中:", len(idxs), " 相邻差:", [idxs[i + 1] - idxs[i] for i in range(min(4, len(idxs) - 1))])

for idx in idxs[:3]:
    # 记录起点：向前找 524 对齐的边界（用 code 字段：u8 长度 + ASCII）
    rec_start = idx - 45
    code_len = data[rec_start]
    code = data[rec_start + 1:rec_start + 1 + code_len].decode("ascii", "ignore")
    name_len = data[idx - 1]
    name = data[idx:idx + name_len].decode("gbk", "ignore")
    # 单位：名称后找 02 + 2字节 ASCII
    unit = None
    for off in range(idx + name_len, idx + name_len + 120):
        if data[off] == 2 and all(32 <= c < 127 for c in data[off + 1:off + 3]):
            unit = data[off + 1:off + 3].decode("ascii", "ignore")
            uoff = off
            break
    # 两个 double：从命中向后扫
    dbls = []
    for off in range(idx + name_len, min(len(data) - 8, idx + 200)):
        v = struct.unpack_from("<d", data, off)[0]
        if v == v and 0 < abs(v) < 1e5 and abs(v - round(v, 4)) < 1e-9:
            dbls.append((off - idx, round(v, 4)))
    print("")
    print("  记录起点 %s  内部码=%r 名称=%r 单位=%r" % (hex(rec_start), code, name, unit))
    print("    double(相对名称起点):", dbls[:8])
