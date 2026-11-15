# -*- coding: utf-8 -*-
"""gcs 盲解 v5（终版尝试）：
 行判据：qty@-8、total@0，且附近（-160..+40）存在 price 使 price*qty≈total（0.2%）
 编号/名称：向前 700B 内找 u8 长度前缀的编号串 + 中文名
 验收：Σ行总价 vs 表-04 (直接工程费 + 技术措施费) 合计；表-04 取费恒等
"""
import struct, re, json, os, sys, glob

OUT = r'D:\dsh\计价软件\out\real_xingfeng'
UNITS = {'m', 'm2', 'm3', 'kg', 't', '个', '台', '套', '组', '根', '块', '座', '樘',
         '10m3', '100m2', '100m', '台班', '工日', '项', '处', '100m3', '10m2'}
FEES = ['直接工程费', '技术措施费', '组织措施费', '价差', '企业管理费', '利润',
        '社保等四项', '上级(行业)管理费', '环保安全文明措施费', '安全防护文明措施费',
        '规费', '税金', '工程费用', '让利', '临时设施费', '检验试验费等六项']


def load(p):
    d = open(p, 'rb').read()
    return d


def gbk_at(d, off, maxlen=60):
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


def fee_values(d):
    out = {}
    for name in FEES:
        b = name.encode('gbk')
        i = 7_000_000
        vals = []
        while True:
            k = d.find(b, i)
            if k < 0:
                break
            i = k + 1
            for base in (k - 1, k):
                p = base + 179
                if 0 <= p < len(d) - 8:
                    v = struct.unpack_from('<d', d, p)[0]
                    if v == v and -1e9 < v < 1e9 and abs(v) > 0.001:
                        vals.append(round(v, 2))
                        break
            if len(vals) >= 8:
                break
        if vals:
            out[name] = vals
    return out


def rows_of(d):
    rows = []
    lo = 7_000_000
    hi = min(len(d), 7_620_000) - 24
    p = lo
    while p < hi:
        tt = struct.unpack_from('<d', d, p)[0]
        if 1e-3 < tt < 1e9:
            qt = struct.unpack_from('<d', d, p - 8)[0]
            if 1e-4 < qt < 1e7:
                price = None
                for back in (16, 24, 32, 40, 8, 48, 56, 64, 72, 80):
                    q = p - back
                    if q < lo:
                        continue
                    v = struct.unpack_from('<d', d, q)[0]
                    if 1e-4 < v < 1e7 and abs(v * qt - tt) <= max(0.05, abs(tt) * 0.002):
                        price = v
                        break
                if price is None:
                    p += 1
                    continue
                code = name = ''
                for back in range(60, 720):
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
                        for k in range(q + 1 + ln, min(q + 1 + ln + 60, len(d) - 2)):
                            t = gbk_at(d, k)
                            if cjk(t) and 2 <= len(t) <= 40:
                                name = t
                                break
                        break
                if not (code and name):
                    p += 1
                    continue
                rows.append(dict(code=code, name=name, qty=round(qt, 6), price=round(price, 6),
                                 total=round(tt, 2), total_off=p))
                p += 16
                continue
        p += 1
    # 去重：按 total_off 邻近
    ded = []
    for r in sorted(rows, key=lambda x: x['total_off']):
        if ded and abs(r['total_off'] - ded[-1]['total_off']) <= 8 and r['total'] == ded[-1]['total']:
            if len(r['code']) > len(ded[-1]['code']):
                ded[-1] = r
            continue
        ded.append(r)
    return ded


def analyse(path, tag):
    d = load(path)
    rows = rows_of(d)
    fv = fee_values(d)
    one = fv.get('直接工程费', [])
    two = fv.get('技术措施费', [])
    # 直接工程费可能同时给出「土建/装饰/合计」，取最后一个作为合计；否则求和
    def total_of(vals):
        if not vals:
            return None
        return vals[-1]
    t1 = total_of(one)
    t2 = sum(two) if len(two) < 3 else two[-1]
    target = None
    if t1 is not None and t2 is not None:
        target = round(t1 + t2, 2)
    s = round(sum(r['total'] for r in rows), 2)
    print('%-46s 行%4d Σ%14.2f | 表-04 一%12s 二%12s 目标%14s | 差%s'
          % (os.path.basename(path)[:44], len(rows), s, t1, t2, target,
             ('%.2f' % (s - target)) if target is not None else '—'))
    return dict(file=os.path.basename(path), rows=len(rows), sum=s, fee=tv if False else fv,
                target=target, diff=(round(s - target, 2) if target is not None else None))


if __name__ == '__main__':
    xf = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
    r = analyse(xf, '兴丰')
    res = [r]
    for p in sorted(glob.glob(r'D:\dsh\计价软件\samples\40#\*.gcs')):
        res.append(analyse(p, '40#'))
    json.dump(res, open(os.path.join(OUT, 'gcs_盲解_40#.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
