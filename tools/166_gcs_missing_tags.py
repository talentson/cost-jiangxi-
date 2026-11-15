# -*- coding: utf-8 -*-
"""侦察：行记录抓不到的文件（配合费/主材不计间接费/分包配套费）里，
   两字母标签分布是什么；无编号命中的标签，其记录头布局是否不同。"""
import struct, os, re
from collections import Counter

ROOT = r'D:\dsh\计价软件\samples'
FILES = [
    os.path.join(ROOT, '兴丰和园5#', '兴丰和园5#配合费项目.gcs'),
    os.path.join(ROOT, '40#', '40#基础以上分包配套费.gcs'),
    os.path.join(ROOT, '40#', '40#基础以上主材不计间接费装饰.gcs'),
]
CODE_RE = re.compile(r'^[A-Z]?\d{1,2}-\d{1,3}')


def s_at(d, off, maxlen=220):
    if off < 0 or off >= len(d):
        return ''
    ln = d[off]
    if not (1 <= ln <= maxlen) or off + 1 + ln > len(d):
        return ''
    try:
        t = d[off + 1:off + 1 + ln].decode('gbk')
    except Exception:
        return ''
    return t if all(ord(c) >= 32 for c in t) else ''


for p in FILES:
    d = open(p, 'rb').read()
    print('\n########', os.path.basename(p), '%.2fMB' % (len(d) / 1048576))
    tags = Counter()
    hits = []
    for i in range(len(d) - 3):
        if d[i] != 2:
            continue
        b1, b2 = d[i + 1], d[i + 2]
        if 97 <= b1 <= 122 and 97 <= b2 <= 122:
            tags[chr(b1) + chr(b2)] += 1
            hits.append((i, chr(b1) + chr(b2)))
    print('标签分布:', dict(tags), '总计', len(hits))
    okc = [(i, t) for i, t in hits if CODE_RE.match(s_at(d, i + 46, 30))]
    print('编号命中(+46):', len(okc))
    # 对前 6 个有编号的锚，打印字段区
    for i, t in okc[:6]:
        print('  %8d %s code=%-12s disp=%-12s name=%-18s unit=%-6s q=%-10.4f p=%-10.4f t=%.2f' % (
            i, t, s_at(d, i + 46, 30), s_at(d, i + 67, 30), s_at(d, i + 108, 220)[:18],
            s_at(d, i + 277, 12),
            struct.unpack_from('<d', d, i + 500)[0], struct.unpack_from('<d', d, i + 492)[0],
            struct.unpack_from('<d', d, i + 508)[0]))
    # 无编号命中的标签：取各标签第一个锚，dump 头 320 字节
    bytag = {}
    for i, t in hits:
        bytag.setdefault(t, i)
    for t, i in bytag.items():
        if any(t == x[1] and abs(i - x[0]) < 4 for x in okc):
            continue
        print('\n  无编号标签 %s @%d 头 200 字节:' % (t, i))
        for o in range(i, min(i + 200, len(d)), 16):
            ch = d[o:o + 16]
            print('    %8d (%+4d) %-47s %s' % (o, o - i, ' '.join('%02x' % b for b in ch),
                                                ''.join(chr(b) if 32 <= b < 127 else '.' for b in ch)))
        print('    → +46 串=%r  +108 串=%r  +179 dbl=%.2f' % (s_at(d, i + 46, 40), s_at(d, i + 108, 60),
                                                              struct.unpack_from('<d', d, i + 179)[0]))
