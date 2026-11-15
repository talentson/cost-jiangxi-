# -*- coding: utf-8 -*-
"""子目索引.Index 解析断点诊断：为何只解出 3,114 条就停，能否续解到 3,319。"""
import struct, os

P = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\子目索引.Index"
raw = open(P, 'rb').read()
print('size', len(raw))
pos = 0
n = 0
while pos + 5 <= len(raw):
    sid = struct.unpack_from('<I', raw, pos)[0]
    p = pos + 4
    l1 = raw[p]
    if not (1 <= l1 <= 40):
        print('BREAK l1=%d at %d (sid=%d, 已解 %d 条)' % (l1, pos, sid, n))
        print('  上下文:', raw[max(0, pos - 16):pos + 48].hex(' '))
        break
    code = raw[p + 1:p + 1 + l1]
    q = p + 1 + l1
    l2 = raw[q]
    if not (1 <= l2 <= 200):
        print('BREAK l2=%d at %d' % (l2, q)); break
    name = raw[q + 1:q + 1 + l2]
    r = q + 1 + l2
    l3 = raw[r + 4] if r + 4 < len(raw) else -1
    if l3 != 12:
        print('BREAK l3=%d at %d (sid=%d, 已解 %d 条) r=%d' % (l3, pos, sid, n, r))
        print('  上下文:', raw[max(0, r - 8):r + 40].hex(' '))
        break
    n += 1
    pos = r + 5 + l3
print('结束 pos=%d/%d 条=%d' % (pos, len(raw), n))
