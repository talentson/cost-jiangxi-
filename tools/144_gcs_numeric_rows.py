# -*- coding: utf-8 -*-
"""在 .gcs 里按「数量,单价,总价,工资总价」4-double、步长 32 扫行，核对 xls 表-01 合计。"""
import struct, sys

P = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
d = open(P, 'rb').read()
XLS_TOTAL = 1246638.02
XLS_ROWS = 58


def scan(start, end, stride=32):
    rows = []
    p = start
    while p + stride <= end:
        v = struct.unpack_from('<4d', d, p)
        q, pr, tot, wage = v
        if (0 < q < 1e7 and 0 < pr < 1e7 and 0 < tot < 1e9 and 1e-4 < tot < 1e9):
            if abs(q * pr - tot) <= max(0.05, abs(tot) * 0.001) or abs(q * pr - tot) / tot < 0.02:
                rows.append((p, q, pr, tot, wage))
                p += stride
                continue
        p += 8
    return rows


# 先粗扫 7.0–8.0MB
cand = scan(7_000_000, min(len(d), 8_000_000))
print('候选行', len(cand))
print('样例:', [(round(r[1], 3), round(r[2], 2), round(r[3], 2)) for r in cand[:6]])
# 连续块：按偏移聚类
blocks = []
cur = []
for r in cand:
    if cur and r[0] - cur[-1][0] <= 64:
        cur.append(r)
    else:
        if cur:
            blocks.append(cur)
        cur = [r]
if cur:
    blocks.append(cur)
blocks.sort(key=len, reverse=True)
print('连续块数', len(blocks), '最大块行数', [len(b) for b in blocks[:5]])
for b in blocks[:3]:
    s = round(sum(x[3] for x in b), 2)
    print('  块 @%d 行%d Σ总价%.2f' % (b[0][0], len(b), s))
print('xls 表-01：行 %d 合计 %.2f' % (XLS_ROWS, XLS_TOTAL))
