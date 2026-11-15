# -*- coding: utf-8 -*-
"""dump .jgs 中「镀锌铁丝」记录附近字节，判记录结构（名称+规格+单位+价格）。"""
import os
import re
import struct

P = r"D:\工作\sjms2010\sz2006\市政价格信息[南昌2011-01].jgs"
data = open(P, "rb").read()
print("文件:", os.path.basename(P), len(data), "B")

kw = "镀锌铁丝".encode("gbk")
idxs = [m.start() for m in re.finditer(re.escape(kw), data)]
print("命中:", len(idxs), [hex(i) for i in idxs[:5]])

for idx in idxs[:2]:
    print("")
    print("=" * 80)
    print("命中 @", hex(idx))
    lo = max(0, idx - 60)
    hi = min(len(data), idx + 160)
    chunk = data[lo:hi]
    print("hex:", chunk.hex(" "))
    print("asc:", "".join(chr(c) if 32 <= c < 127 else "." for c in chunk))
    # 附近 double
    for off in range(lo, hi - 8):
        v = struct.unpack_from("<d", data, off)[0]
        if v == v and 0 < abs(v) < 1e6 and abs(v - round(v, 4)) < 1e-9:
            print("  dbl @%s (rel %+d) = %.4f" % (hex(off), off - idx, v))
    # 附近 GBK 串（简单切分）
    strs = re.findall(rb"[\xa1-\xfe][\xa1-\xfe\x20-\x7e]{1,30}", chunk)
    print("  gbk候选:", [s.decode("gbk", "ignore") for s in strs][:8])
