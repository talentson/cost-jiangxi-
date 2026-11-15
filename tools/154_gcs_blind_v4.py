# -*- coding: utf-8 -*-
"""gcs 盲解 v4：以「单价/数量/总价」三元组为主线（不依赖编号串解析），再向前找编号/名称。"""
import struct, re, json, os, sys

GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
XLS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上建筑.xls'
OUT = r'D:\dsh\计价软件\out\real_xingfeng'
d = open(GCS, 'rb').read()


def gbk_at(off, maxlen=60):
    if not (0 <= off < len(d)):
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


CODE_RE = re.compile(r'^[A-Z]{1,2}\d{1,2}-\d{1,3}[^\x00-\x20]{0,10}$')
triples = []
p = 7_000_000
end = min(len(d), 7_600_000) - 24
while p < end:
    pr = struct.unpack_from('<d', d, p)[0]
    if 1e-4 < pr < 1e7:
        qt = struct.unpack_from('<d', d, p + 8)[0]
        tt = struct.unpack_from('<d', d, p + 16)[0]
        if 1e-4 < qt < 1e7 and 1e-3 < tt < 1e9 and abs(pr * qt - tt) <= max(0.05, abs(tt) * 0.002):
            triples.append((p, round(pr, 6), round(qt, 6), round(tt, 2)))
    p += 1
print('三元组命中', len(triples))

rows = []
for p, pr, qt, tt in triples:
    code = name = unit = ''
    for back in range(40, 620):
        q = p - back
        if q < 0:
            break
        ln = d[q]
        if not (3 <= ln <= 24):
            continue
        try:
            c = d[q + 1:q + 1 + ln].decode('gbk')
        except Exception:
            continue
        if CODE_RE.match(c):
            code = c
            # 名称
            for k in range(q + 1 + ln, min(q + 1 + ln + 60, len(d) - 2)):
                t = gbk_at(k)
                if cjk(t) and 2 <= len(t) <= 40:
                    name = t
                    break
            break
    rows.append(dict(code=code, name=name, unit=unit, price=pr, qty=qt, total=tt, triple_off=p))

# 去重：同一 (qty,price,total) 且偏移相近（<64B）视为同一行
ded = []
for r in sorted(rows, key=lambda x: x['triple_off']):
    if ded and abs(r['triple_off'] - ded[-1]['triple_off']) < 64 and r['total'] == ded[-1]['total']:
        if len(r['code']) > len(ded[-1]['code']):
            ded[-1] = r
        continue
    ded.append(r)
print('去重后行数', len(ded), 'Σ总价', round(sum(r['total'] for r in ded), 2))

# xls 对照
sys.path.insert(0, r'D:\dsh\计价软件\tools')
import importlib.util
spec = importlib.util.spec_from_file_location('xl', r'D:\dsh\计价软件\tools\136_xls_read.py')
xl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(xl)
book = xl.read_xls(XLS)
g1 = next(g for n, g in book.items() if any('表-01' in ' '.join(str(x) for x in r) for r in g))
xr = []
for r in g1:
    c = [str(x).strip() for x in r]
    if len(c) >= 8 and c[0].isdigit() and c[1] and isinstance(r[7], float):
        xr.append((c[1], round(r[7], 2)))
xt = {t for _, t in xr}
rt = {r['total'] for r in ded}
print('xls %d 行 Σ %.2f' % (len(xr), round(sum(t for _, t in xr), 2)))
print('总价命中 %d/%d；缺 %d；多 %d' % (len(xt & rt), len(xt), len(xt - rt), len(rt - xt)))
print('缺失:', sorted(xt - rt)[:8])
json.dump(ded, open(os.path.join(OUT, 'gcs_盲扫行_v4.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
