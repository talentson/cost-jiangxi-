# -*- coding: utf-8 -*-
"""诊断 清单索引.Index 断点：2013 第149条附近 / 人防文件开头。"""
import os, struct

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\清单库"
P13 = os.path.join(ROOT, r"工程量清单项目计量规范(2013-江西)\数据\清单索引.Index")
PRF = os.path.join(ROOT, r"人民防空工程工程量清单计价规范(2015-江西)\数据\清单索引.Index")

def hx(b, base=0):
    out = []
    for i in range(0, len(b), 16):
        c = b[i:i+16]
        out.append('%08X  %-47s  %s' % (base+i, ' '.join('%02X' % x for x in c),
                                        ''.join(chr(x) if 32 <= x < 127 else '.' for x in c)))
    return '\n'.join(out)

d = open(P13, 'rb').read()
# 找 u32==149 且后随 0x09 + 9位数字
for i in range(len(d)-32):
    if struct.unpack_from('<I', d, i)[0] == 149:
        l1 = d[i+4]
        code = d[i+5:i+5+l1]
        if l1 == 9 and all(48 <= c <= 57 for c in code):
            print('found seq149 at 0x%X code=%s' % (i, code.decode()))
            print(hx(d[max(0, i-96):i+96], max(0, i-96)))
            break
else:
    print('no seq149 with 9-digit code')

print('\n== 人防 开头 ==')
r = open(PRF, 'rb').read()
print(hx(r[:256]))
print('\n前5个 u32: ', [struct.unpack_from('<I', r, i)[0] for i in range(0, 40, 4)])
