# -*- coding: utf-8 -*-
"""为 sz2006 / yl2006 找正确记录标记：枚举全部 b'\\x02'+2字节 候选，按「编号+中文名+J基价哨兵」打分。"""
import re, struct, os, collections

SENT = b'\x05J\xbb\xf9\xbc\xdb'
CODE_RE = re.compile(r'^[A-Za-z]{0,3}\d+(-\d+)*$')


def sstr(d, off):
    if off >= len(d):
        return None
    L = d[off]
    if L == 0 or off + 1 + L > len(d):
        return None
    try:
        t = d[off + 1:off + 1 + L].decode('gbk')
    except Exception:
        return None
    return t if all(ord(c) >= 32 for c in t) else None


def cjk(t):
    return t and any('\u4e00' <= c <= '\u9fff' for c in t)


def score_rec(rec):
    s = 0
    code = sstr(rec, 0x18)
    if code and CODE_RE.match(code):
        s += 2
    nm = sstr(rec, 0x42) or sstr(rec, 0x43)
    if cjk(nm):
        s += 2
    unit = sstr(rec, 0xc3)
    if unit and unit.strip() in ('m', 'm2', 'm3', 'kg', 't', '个', '台', '套', '组', '根', '棵', '株', 'm2', '10m3', '100m2', '100m', '座', '处', '项'):
        s += 1
    if rec.find(SENT) >= 0:
        s += 2
    return s


for path in [r'D:\工作\sjms2010\sz2006\szde01.des', r'D:\工作\sjms2010\yl2006\ylde01.des',
             r'D:\工作\sjms2010\sz2006\szde06.des']:
    d = open(path, 'rb').read()
    print('\n==', os.path.basename(path), len(d))
    cnt = collections.Counter(m.group(1) for m in re.finditer(rb'\x02(..)', d, re.S))
    best = []
    for mk, n in cnt.items():
        if n < 20:
            continue
        hits = [m.start() for m in re.finditer(re.escape(b'\x02' + mk), d, re.S)]
        sc = 0
        k = 0
        for h in hits[1:6]:
            rec = d[h:h + 0x600]
            sc += score_rec(rec)
            k += 1
        best.append((sc / max(k, 1), n, mk, sc, k))
    best.sort(reverse=True)
    for b in best[:5]:
        print('   标记 %r 记录 %d 平均分 %.2f (%d/%d)' % (b[2], b[1], b[0], b[3], b[4]))
