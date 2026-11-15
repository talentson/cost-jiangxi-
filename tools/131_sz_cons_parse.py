# -*- coding: utf-8 -*-
"""sz2006 消耗量行解析：费用块之后找行（tag+7B+名称+数值），用「单价×数量≈合价」三元组定槽位。

验证：Σ合价 vs 记录基价（J基价 哨兵 +0x5e）。
输出 out\\sjms修复\\sz2006_消耗量_样例.csv（前 200 条定额）
"""
import re, struct, os, csv, sys

P = r'D:\工作\sjms2010\sz2006\szde01.des'
SENT = b'\x05J\xbb\xf9\xbc\xdb'
OUT = r'D:\dsh\计价软件\out\sjms修复'
os.makedirs(OUT, exist_ok=True)


def gbk(b):
    try:
        t = b.decode('gbk')
    except Exception:
        return None
    return t if t and all(ord(c) >= 32 for c in t) else None


def fee_base(rec):
    fs = rec.find(SENT)
    if fs < 0 or fs + 0x5e + 8 > len(rec):
        return None
    return round(struct.unpack_from('<d', rec, fs + 0x5e)[0], 2)


def rows_of(rec):
    fs = rec.find(SENT)
    if fs < 0:
        return []
    start = fs + 7 * 0xa8            # 7 个费用块之后
    out = []
    n = len(rec)
    i = start
    while i < n - 24:
        tag = rec[i]
        if 1 <= tag <= 0x0f:
            j = i + 8
            k = j
            while k < n and rec[k] == 0:
                k += 1
            if k < n and 1 <= rec[k] <= 60 and k - j <= 0x28:
                L = rec[k]
                nm = gbk(rec[k + 1:k + 1 + L])
                if nm and any('\u4e00' <= c <= '\u9fff' for c in nm):
                    # 名称后 0x140 内收集 double
                    base = k + 1 + L
                    cands = []
                    for o in range(base, min(base + 0x140, n - 7)):
                        v = struct.unpack_from('<d', rec, o)[0]
                        if v == v and 1e-6 < abs(v) < 1e7:
                            cands.append((o - base, round(v, 6)))
                    # 找 (单价, 数量, 合价) 三元组：c ≈ a*b
                    triple = None
                    for (oa, a) in cands:
                        for (ob, b) in cands:
                            if ob <= oa:
                                continue
                            for (oc, c) in cands:
                                if oc <= ob:
                                    continue
                                if abs(a * b - c) <= max(0.02, abs(c) * 0.002):
                                    triple = (oa, a, ob, b, oc, c)
                                    break
                            if triple:
                                break
                        if triple:
                            break
                    out.append(dict(tag=tag, name=nm, triple=triple,
                                    vals=cands[:6]))
                    i = base
                    continue
        i += 1
    return out


d = open(P, 'rb').read()
hits = [m.start() for m in re.finditer(re.escape(b'\x03dx'), d)] + [len(d)]
print('记录', len(hits) - 1)
recs = []
for i in range(len(hits) - 1):
    rec = d[hits[i]:hits[i + 1]]
    b = fee_base(rec)
    rs = rows_of(rec)
    if b is None or not rs:
        continue
    tot = 0.0
    k = 0
    for r in rs:
        if r['triple']:
            tot += r['triple'][5]
            k += 1
    if k:
        recs.append((b, round(tot, 2), k, rs))

print('可用记录', len(recs))
ok = sum(1 for b, t, k, rs in recs if abs(t - b) <= max(0.02, abs(b) * 0.0005))
print('Σ合价=基价 通过 %d/%d' % (ok, len(recs)))
for b, t, k, rs in recs[:6]:
    print('  基价', b, '重算', t, '行', k, [ (r['name'][:8], r['triple']) for r in rs[:3] ])
