# -*- coding: utf-8 -*-
"""sz2006 消耗量行布局探测：费用表之后的字节里找行首标记与行内槽位。

已知：szde01 定额 1-2 人工挖土方三类土，基价 767.51；记录标记 b'\\x03dx'。
做法：取该记录，定位 "J基价" 哨兵，dump 其后 4*0xa8 起的 400 字节，
     枚举 0x00-0x0f 的单字节后跟「7 字节乱码 + 长度前缀中文」的模式，找行首。
"""
import re, struct, sys

P = r'D:\工作\sjms2010\sz2006\szde01.des'
SENT = b'\x05J\xbb\xf9\xbc\xdb'
d = open(P, 'rb').read()
hits = [m.start() for m in re.finditer(re.escape(b'\x03dx'), d)] + [len(d)]
print('记录数', len(hits) - 1)

# 找 1-2 那条（人工挖土方三类土）
target = None
for i in range(len(hits) - 1):
    rec = d[hits[i]:hits[i + 1]]
    if '人工挖土方三类土'.encode('gbk') in rec[:0x200]:
        target = rec
        break
print('目标记录长度', len(target) if target else None)
fs = target.find(SENT)
print('J基价 偏移', fs)
seg = target[fs:fs + 4 * 0xa8 + 400]
print('费用表后 400B hex:', seg[4 * 0xa8:4 * 0xa8 + 400].hex(' ')[:700])

# 枚举行首候选：单字节 tag 后跟 7 字节乱码 + 中文长度串
def is_cjk(b):
    try:
        t = b.decode('gbk')
    except Exception:
        return None
    return t if t and all(ord(c) >= 32 for c in t) and any('\u4e00' <= c <= '\u9fff' for c in t) else None


print('\n行首候选（tag + 7B + 长度+中文）:')
for off in range(fs + 0x10, len(target) - 40):
    tag = target[off]
    if tag in (0, 0xff) or tag > 0x20:
        continue
    j = off + 8
    while j < len(target) and target[j] == 0:
        j += 1
    if j >= len(target) or not (1 <= target[j] <= 60):
        continue
    L = target[j]
    nm = is_cjk(target[j + 1:j + 1 + L])
    if nm:
        # 行内 double
        vals = []
        for o in range(j + 1 + L, min(j + 1 + L + 0x120, len(target)) - 7):
            v = struct.unpack_from('<d', target, o)[0]
            if 0 < v < 1e6 and abs(v) > 1e-9:
                vals.append(round(v, 4))
                if len(vals) >= 5:
                    break
        print('  off=%d tag=0x%02x name=%r L=%d 数值候选=%s' % (off, tag, nm[:14], L, vals[:5]))
