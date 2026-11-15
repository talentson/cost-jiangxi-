# -*- coding: utf-8 -*-
"""sz2006 消耗量行：定行距 L 与行内槽位，用 Σ(单价×数量)=基价 反证。

已定：行首在 fee_start+7*0xa8；单行记录里 单价@+94、数量@+110（相对行首）。
本脚本在候选行距 L 中搜索，使全库 Σ 与基价一致率最高。
"""
import re, struct, os, collections, csv

P = r'D:\工作\sjms2010\sz2006\szde01.des'
SENT = b'\x05J\xbb\xf9\xbc\xdb'
OUT = r'D:\dsh\计价软件\out\sjms修复'
d = open(P, 'rb').read()
hits = [m.start() for m in re.finditer(re.escape(b'\x03dx'), d)] + [len(d)]


def base_of(rec):
    fs = rec.find(SENT)
    if fs < 0 or fs + 0x5e + 8 > len(rec):
        return None, None
    b = round(struct.unpack_from('<d', rec, fs + 0x5e)[0], 2)
    return fs, b


recs = []
for i in range(len(hits) - 1):
    rec = d[hits[i]:hits[i + 1]]
    fs, b = base_of(rec)
    if fs is None:
        continue
    recs.append((rec, fs, b))
print('记录', len(recs))

def try_L(rec, fs, b, L, nslots=80):
    start = fs + 7 * 0xa8
    tot = 0.0
    k = 0
    for r in range(start, min(start + L * nslots, len(rec) - 8), L):
        try:
            price = struct.unpack_from('<d', rec, r + 94)[0]
            qty = struct.unpack_from('<d', rec, r + 110)[0]
        except Exception:
            break
        if not (0 < price < 1e6 and 0 < qty < 1e6):
            break
        tot += price * qty
        k += 1
    return k, round(tot, 2)

best = []
for L in (0x7d, 0x80, 0x84, 0x88, 0x8a, 0x8c, 0x90, 0x94, 0x98, 0xa0, 0xa8, 0xb0, 0xb8):
    ok = 0
    total = 0
    for rec, fs, b in recs:
        k, t = try_L(rec, fs, b, L)
        if k == 0:
            continue
        total += 1
        if abs(t - b) <= max(0.02, abs(b) * 0.0005):
            ok += 1
    best.append((ok, total, L))
    print('L=0x%02x 通过 %d/%d' % (L, ok, total))
best.sort(reverse=True)
print('\n最佳 L:', best[:3])
