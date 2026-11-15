# -*- coding: utf-8 -*-
"""看 2013 清单索引 第148条之后的字节，判断第二段结构。"""
import os, struct

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\清单库"
P13 = os.path.join(ROOT, r"工程量清单项目计量规范(2013-江西)\数据\清单索引.Index")

def hx(b, base=0, n=512):
    out = []
    for i in range(0, min(len(b), n), 16):
        c = b[i:i+16]
        out.append('%08X  %-47s  %s' % (base+i, ' '.join('%02X' % x for x in c),
                                        ''.join(chr(x) if 32 <= x < 127 else '.' for x in c)))
    return '\n'.join(out)

d = open(P13, 'rb').read()

# 手工重放到第148条
pos = 0
seq = 1
recs = []
while True:
    v = struct.unpack_from('<I', d, pos)[0]
    if v != seq:
        break
    l1 = d[pos+4]; code = d[pos+5:pos+5+l1]
    q = pos + 5 + l1
    l2 = d[q]; name = d[q+1:q+1+l2]
    tail = d[q+1+l2:q+1+l2+17]
    recs.append((seq, code.decode('gbk'), name.decode('gbk'), pos))
    pos = q + 1 + l2 + 17
    seq += 1

print('解析到 %d 条, 下一条应 seq=%d, 偏移=0x%X (%d)' % (len(recs), seq, pos, pos))
print(hx(d, pos-40))
print('\n后续 u32 序列:', [struct.unpack_from('<I', d, pos + i*4)[0] for i in range(8)])
print('后续单独字节:', d[pos:pos+64].hex(' '))
