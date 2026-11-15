# -*- coding: utf-8 -*-
"""用 xls 已知数值反查 .gcs 记录布局：搜 double，看上下文串与记录间距。"""
import struct, re, sys, collections

P = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
d = open(P, 'rb').read()
TARGETS = [28.441, 1496.53, 42562.81, 2266.05, 24110.77, 10.64]


def find_double(d, val, tol=1e-6, limit=6):
    out = []
    b = struct.pack('<d', val)
    i = 0
    while True:
        j = d.find(b, i)
        if j < 0:
            break
        out.append(j)
        i = j + 1
        if len(out) >= limit:
            break
    return out


def gbk_near(d, off, span=160):
    seg = d[max(0, off - span):off + span]
    # 取可打印 GBK 片段
    best = []
    cur = []
    i = 0
    while i < len(seg) - 1:
        lo, hi = seg[i], seg[i + 1]
        if (0x81 <= lo <= 0xFE and 0x40 <= hi <= 0xFE) or 0x20 <= lo <= 0x7E:
            cur.append(seg[i:i + 2] if 0x81 <= lo <= 0xFE else seg[i:i + 1])
            i += 2 if 0x81 <= lo <= 0xFE else 1
        else:
            if len(cur) >= 3:
                best.append(b''.join(cur).decode('gbk', 'ignore'))
            cur = []
            i += 1
    if len(cur) >= 3:
        best.append(b''.join(cur).decode('gbk', 'ignore'))
    return best


for t in TARGETS:
    offs = find_double(d, t)
    print('\n值 %.3f 命中 %d 处: %s' % (t, len(offs), offs[:5]))
    for o in offs[:2]:
        print('   @%d 上下文串: %r' % (o, gbk_near(d, o)))
        # 附近其它 double
        vals = []
        for k in range(-64, 129, 8):
            v = struct.unpack_from('<d', d, o + k)[0]
            if v == v and 1e-4 < abs(v) < 1e8:
                vals.append((k, round(v, 4)))
        print('   附近 double:', vals[:10])
