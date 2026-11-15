# -*- coding: utf-8 -*-
"""gcs 盲解 v8 侦察：未命中行（A10-54/A11-5/A12-21/B10-38/B1-4换）的记录头标签是什么。
在 [total-700, total-380] 内扫 u8-len 前缀短 ASCII 标记，并打印该区间 hex。"""
import struct, json, os

GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
OUT = r'D:\dsh\计价软件\out\real_xingfeng'
d = open(GCS, 'rb').read()
truth = json.load(open(os.path.join(OUT, 'gcs_行布局.json'), encoding='utf-8'))['rows']

targets = ['A10-54', 'A11-5×j1.4换', 'A12-21×j1.04换', 'B10-38', 'B1-4换']
picks = []
for t in truth:
    if t['code'] in targets:
        picks.append(t)

for t in picks:
    off = t['off']
    print('\n=== %s  %s  total=%.2f off=%d (记录起约 %d) ===' %
          (t['code'], t['name'][:16], t['total_gcs'], off, off - 508))
    lo = off - 560
    seg = d[lo:off - 400]
    # 扫 len 前缀短串
    for i in range(lo, off - 400):
        ln = d[i]
        if 2 <= ln <= 140 and i + 1 + ln <= len(d):
            try:
                s = d[i + 1:i + 1 + ln].decode('gbk')
            except Exception:
                continue
            if all(ord(c) >= 32 for c in s) and any(c.isalnum() or '\u4e00' <= c <= '\u9fff' for c in s):
                print('   %8d (%+5d) len=%-3d %r' % (i, i - (off - 508), ln, s[:50]))
    print('   -- hex [+500,+528] 前的锚区 --')
    for o in range(off - 528, off - 496, 16):
        ch = d[o:o + 16]
        print('   %8d  %-47s %s' % (o, ' '.join('%02x' % b for b in ch),
                                    ''.join(chr(b) if 32 <= b < 127 else '.' for b in ch)))
