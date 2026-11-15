# -*- coding: utf-8 -*-
"""诊断 sz2006 / yl2006 的 .des 记录标记，找出与 tj2005（可正常解析）的差异。"""
import re, struct, os, collections, sys

FILES = [
    (r'D:\工作\sjms2010\tj2005\Atjde01.des', 'tj2005 正常样本'),
    (r'D:\工作\sjms2010\sz2006\szde01.des', 'sz2006 损坏'),
    (r'D:\工作\sjms2010\yl2006\ylde01.des', 'yl2006 损坏'),
]
SENT = b'\x05J\xbb\xf9\xbc\xdb'   # "J基价"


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


for path, tag in FILES:
    d = open(path, 'rb').read()
    print('\n== %s  %s  %d 字节' % (tag, os.path.basename(path), len(d)))
    cnt = collections.Counter()
    for m in re.finditer(rb'\x02([\x20-\x7e]{2})', d):
        cnt[m.group(1)] += 1
    top = cnt.most_common(6)
    print('  标记候选 top6:', [(k.decode('latin1'), v) for k, v in top])
    print('  "J基价" 哨兵出现:', d.count(SENT))
    for mk, n in top[:3]:
        marker = b'\x02' + mk
        hits = [m.start() for m in re.finditer(re.escape(marker), d)]
        if len(hits) < 3:
            continue
        # 抽样 3 条：名称/编号/单位/基价
        samples = []
        for h in hits[1:4]:
            rec = d[h:h + 0x400]
            nm = sstr(rec, 0x42) or sstr(rec, 0x43)
            code = sstr(rec, 0x18)
            unit = sstr(rec, 0xc3)
            fs = rec.find(SENT)
            fee = None
            if fs >= 0 and fs + 0x5e + 8 <= len(rec):
                fee = round(struct.unpack_from('<d', rec, fs + 0x5e)[0], 2)
            samples.append((code, (nm or '')[:14], unit, fs, fee))
        print('   marker=%r 记录 %d 条；抽样 %s' % (mk.decode('latin1'), len(hits), samples))
