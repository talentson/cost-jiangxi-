# -*- coding: utf-8 -*-
"""gcs 盲解 v2：费用块（447 步长、+179 金额、记录首为 GBK 标签）+ 表-01 行三元组盲扫。"""
import struct, re, sys, json, os

GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
OUT = r'D:\dsh\计价软件\out\real_xingfeng'
d = open(GCS, 'rb').read()
STRIDE, VALOFF = 447, 179
UNITS = {'m', 'm2', 'm3', 'kg', 't', '个', '台', '套', '组', '根', '块', '座', '樘',
         '10m3', '100m2', '100m', '台班', '工日', '项', '处', '100m3', '10m2'}


def gbk_at(off, maxlen=60):
    if off >= len(d):
        return ''
    ln = d[off]
    if not (1 <= ln <= maxlen) or off + 1 + ln > len(d):
        return ''
    try:
        t = d[off + 1:off + 1 + ln].decode('gbk')
    except Exception:
        return ''
    return t if all(ord(c) >= 32 for c in t) else ''


def cjk(t):
    return t and any('\u4e00' <= c <= '\u9fff' for c in t)


# ---------- A 费用块 ----------
best = None
for base in range(7_550_000, min(len(d), 7_720_000)):
    if not cjk(gbk_at(base)):
        continue
    vals = []
    for k in range(14):
        p = base + k * STRIDE + VALOFF
        if p + 8 > len(d):
            vals = []
            break
        v = struct.unpack_from('<d', d, p)[0]
        if not (v == v and 0.005 <= abs(v) < 1e8):
            vals = []
            break
        vals.append(round(v, 2))
    if len(vals) == 14:
        best = (base, vals)
        break
print('费用块 base =', best[0] if best else None)
if best:
    base, vals = best
    fee = []
    for k in range(14):
        nm = gbk_at(base + k * STRIDE)
        v = struct.unpack_from('<d', d, base + k * STRIDE + VALOFF)[0]
        fee.append(dict(i=k, name=nm, val=round(v, 2)))
        print('  %2d %-16s %12.2f' % (k, nm[:16], v))
    json.dump(fee, open(os.path.join(OUT, 'gcs_费用块.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- B 表-01 行盲扫 ----------
rows = []
seen = set()
for off in range(7_000_000, min(len(d), 7_560_000)):
    ln = d[off]
    if not (3 <= ln <= 24):
        continue
    raw = d[off + 1:off + 1 + ln]
    if not raw[:1].isalpha():
        continue
    try:
        code = raw.decode('gbk')
    except Exception:
        continue
    if not re.fullmatch(r'[A-Z]{1,2}\d{1,2}-\d{1,3}[^\x00-\x20]{0,8}', code):
        continue
    name = ''
    unit = ''
    for k in range(off + 1 + ln, min(off + 1 + ln + 60, len(d) - 2)):
        t = gbk_at(k)
        if cjk(t) and 2 <= len(t) <= 40:
            name = t
            nb = k + 1 + len(t.encode('gbk'))
            for q in range(nb, min(nb + 30, len(d) - 2)):
                u = gbk_at(q)
                if u in UNITS:
                    unit = u
                    break
            break
    triple = None
    for p in range(off + 1 + ln, min(off + 1 + ln + 760, len(d) - 24)):
        pr = struct.unpack_from('<d', d, p)[0]
        if not (1e-4 < pr < 1e7):
            continue
        qt = struct.unpack_from('<d', d, p + 8)[0]
        tt = struct.unpack_from('<d', d, p + 16)[0]
        if 1e-4 < qt < 1e7 and 1e-3 < tt < 1e9 and abs(pr * qt - tt) <= max(0.05, abs(tt) * 0.002):
            triple = (p, pr, qt, tt)
            break
    if not triple:
        continue
    key = (code, triple[3])
    if key in seen:
        continue
    seen.add(key)
    rows.append(dict(code=code, name=name, unit=unit, price=round(triple[1], 6),
                     qty=round(triple[2], 6), total=round(triple[3], 2), off=off))
print('\n盲扫行数', len(rows), 'Σ总价', round(sum(r['total'] for r in rows), 2))
for r in rows[:10]:
    print('  ', r['code'], r['name'][:16], r['unit'], r['qty'], r['price'], r['total'])
json.dump(rows, open(os.path.join(OUT, 'gcs_盲扫行.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
