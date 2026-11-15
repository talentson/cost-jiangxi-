# -*- coding: utf-8 -*-
"""gcs 盲解 v7 侦察：把一条已知行（A3-67 @总价 93846.83）的记录区完整打印：
GBK 串（u8 长度前缀）+ IEEE double，带偏移，找出记录边界与字段顺序。"""
import struct, re, json, os

GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
OUT = r'D:\dsh\计价软件\out\real_xingfeng'
d = open(GCS, 'rb').read()

rows = json.load(open(os.path.join(OUT, 'gcs_盲扫行_v6.json'), encoding='utf-8'))
print('v6 行数', len(rows))

def is_gbk_ok(b):
    try:
        t = b.decode('gbk')
        return all(ord(c) >= 32 for c in t)
    except Exception:
        return False

def annotate(p0, p1, label):
    print('\n=== %s  [%d, %d) ===' % (label, p0, p1))
    i = p0
    while i < p1:
        # 先试 GBK 串（u8 长度前缀）
        ln = d[i]
        hit = False
        if 2 <= ln <= 60 and i + 1 + ln <= len(d):
            seg = d[i + 1:i + 1 + ln]
            if is_gbk_ok(seg):
                t = seg.decode('gbk')
                if any('\u4e00' <= c <= '\u9fff' or c.isalnum() for c in t):
                    print('  %8d  STR len=%d  %r' % (i, ln, t))
                    i += 1 + ln
                    hit = True
        if hit:
            continue
        # 试 double
        if i + 8 <= len(d):
            v = struct.unpack_from('<d', d, i)[0]
            if v == v and abs(v) > 1e-8 and abs(v) < 1e10:
                s = repr(v)
                if len(s) <= 20 and ('e' not in s or abs(v) > 1e-6):
                    print('  %8d  DBL %.10g' % (i, v))
                    i += 8
                    continue
        i += 1

# 取前三条有编号的行，看总价前 520B ~ 后 120B
for r in rows[:3]:
    annotate(max(0, r['off'] - 520), min(len(d), r['off'] + 120),
             '%s %s total=%.2f off=%d' % (r['code'], r['name'][:12], r['total'], r['off']))

# 章节记录 374 字节定长：验一条
print('\n=== 章节记录 @19661 (374B) ===')
annotate(19661, 19661 + 374, 'chapter rec')
