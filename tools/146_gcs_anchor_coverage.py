# -*- coding: utf-8 -*-
"""gcs ↔ xls 锚点覆盖测试：xls 表-01 的 58 行「总价」在 gcs 里是否都能找到（double 精确匹配）。"""
import struct, sys, os, json
sys.path.insert(0, r'D:\dsh\计价软件\tools')
import importlib.util

spec = importlib.util.spec_from_file_location('xl', r'D:\dsh\计价软件\tools\136_xls_read.py')
xl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(xl)

GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
XLS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上建筑.xls'
d = open(GCS, 'rb').read()
book = xl.read_xls(XLS)
g1 = next(g for n, g in book.items() if any('表-01' in ' '.join(str(x) for x in r) for r in g))
rows = []
for r in g1:
    c = [str(x).strip() for x in r]
    if len(c) < 8:
        continue
    if c[0].isdigit() and c[1] and isinstance(r[7], float):
        rows.append((c[1], c[2], r[4], r[5], r[7]))
print('xls 表-01 明细行', len(rows), '合计 %.2f' % sum(r[4] for r in rows))

# 索引全部 double 值（采样：在 7.0-8.0MB 区间每 8 字节）
idx = {}
for off in range(7_000_000, min(len(d), 8_000_000) - 7):
    v = struct.unpack_from('<d', d, off)[0]
    idx.setdefault(v, []).append(off)

hit = 0
miss = []
for code, name, qty, price, total in rows:
    key = total
    # 精确匹配
    if key in idx:
        hit += 1
    else:
        # 允许 0.01 内（浮点表示）
        found = False
        for k in idx:
            if abs(k - key) <= 0.005:
                found = True
                break
        if found:
            hit += 1
        else:
            miss.append((code, name[:16], qty, price, total))
print('总价命中 %d / %d' % (hit, len(rows)))
for m in miss[:6]:
    print('  未命中:', m)
