# -*- coding: utf-8 -*-
"""gcs 盲解 v7：以 STR 'ax' 为记录锚，核准一条记录的十六进制布局；
并扫描全文件 'ax' 锚点数量与间距（判断是否为唯一行记录类型）。"""
import struct, re, os

GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
d = open(GCS, 'rb').read()
print('size', len(d))

def hexdump(p0, p1, base=None):
    base = base if base is not None else p0
    for o in range(p0, p1, 16):
        chunk = d[o:o + 16]
        hx = ' '.join('%02x' % b for b in chunk)
        asc = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
        try:
            g = chunk.decode('gbk')
            g = ''.join(c if ord(c) >= 32 else '.' for c in g)
        except Exception:
            g = ''
        print('%8d (%+5d)  %-47s  %-16s %s' % (o, o - base, hx, asc, g))

print('\n### A3-41 record: ax@7189793, total@7190301 (rel +508)')
hexdump(7189785, 7189857, 7189793)
print('...')
hexdump(7190057, 7190361, 7189793)

# 扫描 'ax' 锚：len=2 前缀 + b'ax'
anch = []
i = 0
while True:
    j = d.find(b'\x02ax', i)
    if j < 0:
        break
    anch.append(j)
    i = j + 3
print('\n### 02ax 锚点 %d 个' % len(anch))
print('前 10:', anch[:10])
sizes = {}
for k in range(1, len(anch)):
    gap = anch[k] - anch[k - 1]
    sizes[gap] = sizes.get(gap, 0) + 1
top = sorted(sizes.items(), key=lambda x: -x[1])[:15]
print('相邻间距分布 top15:', top)

# 其他可能的行/子记录标记：扫描形如 u8len + 2~4 ASCII 字母串
tags = {}
for i in range(len(d) - 8):
    ln = d[i]
    if 2 <= ln <= 4:
        seg = d[i + 1:i + 1 + ln]
        if seg.isalpha() and seg.islower():
            t = seg.decode('ascii')
            tags[t] = tags.get(t, 0) + 1
top = sorted(tags.items(), key=lambda x: -x[1])[:25]
print('\n### 小写 ASCII 短标记 top25:', top)
