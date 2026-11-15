# -*- coding: utf-8 -*-
"""gcs 盲解 v6：用章节名（第X章…）分段，段内收行（数量@总价-8、编号/名称在前 700B）。"""
import struct, re, json, os, sys

GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
OUT = r'D:\dsh\计价软件\out\real_xingfeng'
d = open(GCS, 'rb').read()
CH = re.compile(rb'\xd6\xda[\xa1-\xfe]{2,6}\xd5\xc2')  # "第..章" GBK 粗匹配

# 找章节串（长度前缀 + GBK）
chap = []
i = 0
while i < len(d) - 8:
    ln = d[i]
    if 6 <= ln <= 40:
        try:
            t = d[i + 1:i + 1 + ln].decode('gbk')
        except Exception:
            t = ''
        if re.match(r'^第[一二三四五六七八九十]+章', t or ''):
            chap.append((i, t))
            i += 1 + ln
            continue
    i += 1
print('章节标记', len(chap))
for off, t in chap:
    print('  %8d %s' % (off, t))

# 段内收行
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
bounds = [off for off, _ in chap] + [len(d)]
rows = []
for si in range(len(chap)):
    lo, hi = bounds[si], bounds[si + 1]
    p = lo
    while p < hi - 24:
        tt = struct.unpack_from('<d', d, p)[0]
        if 1e-3 < tt < 1e9:
            qt = struct.unpack_from('<d', d, p - 8)[0] if p >= 8 else 0
            if 1e-4 < qt < 1e7:
                price = None
                for back in (16, 24, 32, 40, 48, 56, 64, 8):
                    q = p - back
                    if q < lo:
                        continue
                    v = struct.unpack_from('<d', d, q)[0]
                    if 1e-4 < v < 1e7 and abs(v * qt - tt) <= max(0.05, abs(tt) * 0.002):
                        price = v
                        break
                if price:
                    code = name = ''
                    for back in range(40, 760):
                        q = p - back
                        if q < lo:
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
                            for k in range(q + 1 + ln, min(q + 1 + ln + 60, len(d) - 2)):
                                t = gbk_at(k)
                                if cjk(t) and 2 <= len(t) <= 40:
                                    name = t
                                    break
                            break
                    if code:
                        rows.append(dict(seg=chap[si][1], code=code, name=name, qty=round(qt, 6),
                                         price=round(price, 6), total=round(tt, 2), off=p))
                    p += 16
                    continue
        p += 1

# 去重按偏移
ded = []
for r in sorted(rows, key=lambda x: x['off']):
    if ded and abs(r['off'] - ded[-1]['off']) <= 8 and r['total'] == ded[-1]['total']:
        continue
    ded.append(r)
print('\n分段收行 %d，Σ总价 %.2f' % (len(ded), round(sum(r['total'] for r in ded), 2)))
for r in ded[:10]:
    print('  ', r['seg'], r['code'], r['name'][:14], r['qty'], r['price'], r['total'])
json.dump(ded, open(os.path.join(OUT, 'gcs_盲扫行_v6.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
