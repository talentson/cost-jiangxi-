# -*- coding: utf-8 -*-
"""神机妙算工程文件 .gcs 格式侦察：头、熵分布、压缩/加密、明文锚点、数值分布。"""
import sys, os, math, collections, re, zlib, struct

P = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
XLS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上建筑.xls'
d = open(P, 'rb').read()
print('size', len(d))
print('头 64B:', d[:64])
print('可打印:', re.sub(rb'[^\x20-\x7e]', b'.', d[:64]).decode('ascii'))


def ent(b):
    if not b:
        return 0
    c = collections.Counter(b)
    n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c.values())


print('\n熵分布（每 64KB）:')
for i in range(0, min(len(d), 1024 * 1024), 64 * 1024):
    print('  %8d 熵%.2f' % (i, ent(d[i:i + 64 * 1024])))

# 压缩探测
print('\n压缩探测:')
for sig, name in [(b'\x78\x9c', 'zlib'), (b'\x1f\x8b', 'gzip'), (b'BZh', 'bz2'), (b'\xfd7zXZ', 'xz')]:
    offs = [m.start() for m in re.finditer(re.escape(sig), d[:200000])][:3]
    print('  %s: %s' % (name, offs))

# GBK 串
def gbk_runs(b, minlen=6):
    out = []
    i = 0
    cur = []
    start = 0
    while i < len(b) - 1:
        lo, hi = b[i], b[i + 1]
        if 0x81 <= lo <= 0xFE and 0x40 <= hi <= 0xFE:
            if not cur:
                start = i
            cur.append(b[i:i + 2])
            i += 2
        elif 0x20 <= lo <= 0x7E:
            if not cur:
                start = i
            cur.append(b[i:i + 1])
            i += 1
        else:
            if len(cur) >= minlen:
                try:
                    t = b''.join(cur).decode('gbk')
                    if any('\u4e00' <= c <= '\u9fff' for c in t):
                        out.append((start, t))
                except Exception:
                    pass
            cur = []
            i += 1
    return out


runs = gbk_runs(d)
print('\nGBK 串（≥6）数量:', len(runs))
for off, t in runs[:25]:
    print('  %8d %r' % (off, t[:40]))

# 锚点
for kw in ('工程名称', '表-01', '定额编号', '人工费', '综合单价', '合计', '单位工程'):
    enc = kw.encode('gbk')
    offs = [m.start() for m in re.finditer(re.escape(enc), d)][:3]
    print('锚点 %-6s 出现 %d 位置 %s' % (kw, d.count(enc), offs))

# double 分布
cnt = 0
sample = []
for off in range(0, min(len(d), 2 * 1024 * 1024) - 7, 8):
    v = struct.unpack_from('<d', d, off)[0]
    if v == v and 1e-4 < abs(v) < 1e7:
        cnt += 1
        if len(sample) < 8:
            sample.append((off, round(v, 4)))
print('\n对齐 double(1e-4~1e7) 前 2MB 计数 %d，样例 %s' % (cnt, sample))
