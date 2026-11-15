# -*- coding: utf-8 -*-
"""gcs 盲解第 2 步：找文件内「合计」字段（double）与表-04 标签，建立无 xls 的验收基准。"""
import struct, re, sys

GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
d = open(GCS, 'rb').read()


def find_double(v, tol=1e-6, limit=8):
    out = []
    i = 0
    b = struct.pack('<d', v)
    while True:
        k = d.find(b, i)
        if k < 0:
            break
        out.append(k)
        i = k + 1
        if len(out) >= limit:
            break
    return out


print('xls 表-01 合计 1246638.02 位置:', find_double(1246638.02))
print('xls 土建造价合计 2748694.73 位置:', find_double(2748694.73))
print('xls 装饰造价合计 9112.59 位置:', find_double(9112.59))
print('xls 总计 2757807.32 位置:', find_double(2757807.32))

for kw in ('造价合计', '工程费用', '工程造', '合计', '总造价', '直接工程费', '税金'):
    b = kw.encode('gbk')
    offs = []
    i = 0
    while True:
        k = d.find(b, i)
        if k < 0:
            break
        offs.append(k)
        i = k + 1
        if len(offs) >= 6:
            break
    print('%-8s 出现 %d 次 %s' % (kw, len(offs), offs[:6]))
