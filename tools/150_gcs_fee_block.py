# -*- coding: utf-8 -*-
"""gcs 盲解第 3 步：定位表-04 取费块的「标签→double」结构，做验收锚。"""
import struct, sys

GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
d = open(GCS, 'rb').read()

TARGETS = {
    '表-01合计?': 1246638.02,
    '直接工程费': 893231.85,
    '技术措施费': 349555.39,
    '组织措施费': 42627.6,
    '价差': 1275973.0,
    '企业管理费': 70055.11,
    '利润': 54218.8,
    '社保': 75418.35,
    'AW': 17821.29,
    'FW': 38700.12,
    '规费': 75418.35,
    '税金': 94843.9,
    '工程费用': 2873745.29,
    '让利': -125050.56,
    '土建合计': 2748694.73,
    '装饰合计': 9112.59,
    '总计': 2757807.32,
}


def near_doubles(val, tol=0.05, limit=6):
    out = []
    import math
    lo, hi = val - tol, val + tol
    for off in range(7_500_000, min(len(d), 7_900_000) - 7):
        v = struct.unpack_from('<d', d, off)[0]
        if v == v and lo <= v <= hi:
            out.append((off, round(v, 4)))
            if len(out) >= limit:
                break
    return out


print('== 表-04 数值定位（7.5–7.9MB）==')
for name, v in TARGETS.items():
    hits = near_doubles(v)
    print('  %-8s %.2f -> %s' % (name, v, hits[:4]))

print('\n== 标签附近字节 ==')
for kw in ('直接工程费', '技术措施费', '工程费用', '造价合计', '税金', '规费'):
    b = kw.encode('gbk')
    k = d.find(b, 7_500_000)
    if k < 0:
        print('  %s 未找到' % kw)
        continue
    seg = d[k:k + 160]
    vals = []
    for i in range(0, len(seg) - 7):
        v = struct.unpack_from('<d', seg, i)[0]
        if v == v and 1e-3 < abs(v) < 1e8:
            vals.append((i, round(v, 4)))
    print('  %-6s @%d 后 160B 内 double: %s' % (kw, k, vals[:8]))
