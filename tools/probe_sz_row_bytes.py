# -*- coding: utf-8 -*-
"""dump 一条 sz 定额的消耗量行原始字节（0xa8），标出所有可打印 GBK 串与 double 候选。"""
import re, struct, os

D = r"D:\工作\sjms2010\sz2006"
SENT = b'\x05J\xbb\xf9\xbc\xdb'
L = 0xa8


def gbk_at(rec, off):
    if off >= len(rec):
        return None
    ln = rec[off]
    if 1 <= ln <= 60 and off + 1 + ln <= len(rec):
        try:
            t = rec[off + 1:off + 1 + ln].decode('gbk')
            if t and all(ord(c) >= 32 for c in t):
                return t
        except Exception:
            return None
    return None


data = open(os.path.join(D, "szde01.des"), 'rb').read()
hits = [m.start() for m in re.finditer(re.escape(b'\x03dx'), data)] + [len(data)]
shown = 0
for i in range(len(hits) - 1):
    rec = data[hits[i]:hits[i + 1]]
    fs = rec.find(SENT)
    if fs < 0:
        continue
    code = None
    for off in (0x18, 0x2c):
        t = gbk_at(rec, off)
        if t:
            code = t; break
    if code != "1-1":
        continue
    print("记录长度:", len(rec), " 哨兵@", hex(fs), " 行区起点", hex(fs + 7 * L))
    for r in range(fs + 7 * L, min(fs + 7 * L + 2 * L, len(rec)), L):
        print("=" * 80)
        print("行起始:", hex(r))
        row = rec[r:r + L]
        print("  前 32 字节 hex:", row[:32].hex(" "))
        print("  全行 hex:", row.hex(" "))
        for off in range(0, L):
            t = gbk_at(rec, r + off)
            if t and len(t) >= 1:
                print("     str@+%-3d len=%d: %r" % (off, row[off] if off < L else -1, t))
        for off in range(0, L - 8):
            v = struct.unpack_from('<d', row, off)[0]
            if v == v and 0 < abs(v) < 1e7 and abs(v - round(v, 6)) < 1e-9:
                print("     dbl@+%-3d = %.6f" % (off, v))
    shown += 1
    if shown >= 1:
        break
