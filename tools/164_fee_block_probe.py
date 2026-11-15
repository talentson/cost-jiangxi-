# -*- coding: utf-8 -*-
"""表-04 费用块：447 字节定长，标签裸 GBK 在 +0，金额 double 在 +176。
以兴丰 7,640,724 为锚，前后各走若干条，打印 label/公式/金额，确认真实字段。"""
import struct, os

GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
d = open(GCS, 'rb').read()


def lbl(off, n=64):
    b = d[off:off + n]
    z = b.find(b'\x00')
    if z > 0:
        b = b[:z]
    try:
        t = b.decode('gbk')
    except Exception:
        return ''
    return t if all(ord(c) >= 32 for c in t) else ''


def dbl(off):
    v = struct.unpack_from('<d', d, off)[0]
    return v if v == v else 0.0


anchor = 7640724
print('=== 费用块（步长 447，值 @+176）===')
for k in range(-6, 26):
    o = anchor + k * 447
    if o < 0 or o + 184 > len(d):
        continue
    L = lbl(o)
    v = dbl(o + 179)
    # 公式串：+63 起 len 前缀
    f = ''
    ln = d[o + 63]
    if 1 <= ln <= 60:
        try:
            f = d[o + 64:o + 64 + ln].decode('gbk')
        except Exception:
            f = ''
    print('  k=%+3d %8d  值=%15.2f  标签=%-22s 公式=%s' % (k, o, v, L[:22], f[:40]))
