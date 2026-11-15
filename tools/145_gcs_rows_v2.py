# -*- coding: utf-8 -*-
"""gcs 数值行提取 v2：行不 8 对齐 → 逐字节扫，按 +32 链接成块，核对 xls 表-01 合计。"""
import struct, sys

P = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
d = open(P, 'rb').read()
XLS_TOTAL = 1246638.02
XLS_ROWS = 58


def plausible(q, pr, tot):
    if not (1e-4 < q < 1e7 and 1e-4 < pr < 1e7 and 1e-3 < tot < 1e9):
        return False
    return abs(q * pr - tot) <= max(0.05, abs(tot) * 0.002)


A, B = 7_400_000, min(len(d), 7_750_000)
starts = []
p = A
while p < B - 32:
    q, pr, tot, wage = struct.unpack_from('<4d', d, p)
    if plausible(q, pr, tot):
        starts.append(p)
        p += 32
    else:
        p += 1
print('候选行首', len(starts))
# 链接：相邻行首差 32
blocks = []
cur = [starts[0]] if starts else []
for s in starts[1:]:
    if s - cur[-1] == 32:
        cur.append(s)
    else:
        if len(cur) >= 3:
            blocks.append(cur)
        cur = [s]
if len(cur) >= 3:
    blocks.append(cur)
blocks.sort(key=len, reverse=True)
print('块数', len(blocks), '最大块行数', [len(b) for b in blocks[:6]])
for b in blocks[:4]:
    rows = [struct.unpack_from('<4d', d, off) for off in b]
    s = round(sum(r[2] for r in rows), 2)
    print('  @%d 行%d Σ总价%.2f 首行(量%.3f 价%.2f 总%.2f)' % (b[0], len(b), s, rows[0][0], rows[0][1], rows[0][2]))
    if abs(s - XLS_TOTAL) <= 0.05:
        print('   >>> 与 xls 表-01 合计一致！行数 %d（xls %d）' % (len(b), XLS_ROWS))
