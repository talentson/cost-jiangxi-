# -*- coding: utf-8 -*-
"""清单数据.dat 结构注解：标出所有「长度前缀 + GBK 串」并给出区间，供人读结构。"""
import os, struct, io, re

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\清单库"
OUT = r"D:\dsh\计价软件\out"
P = os.path.join(ROOT, r"工程量清单项目计量规范(2013-江西)\数据\清单数据.dat")

d = open(P, 'rb').read()

def cjk(b):
    try:
        s = b.decode('gbk')
    except Exception:
        return None
    bad = sum(1 for c in s if ord(c) < 32 and c not in '\t')
    if bad or not s:
        return None
    return s

def find_str(b, off, maxlen=512):
    """在 off 处尝试 1 字节 或 4 字节 长度前缀"""
    out = []
    for w in (1, 4):
        if off + w >= len(b):
            continue
        L = b[off] if w == 1 else struct.unpack_from('<I', b, off)[0]
        if not (0 < L < maxlen) or off + w + L > len(b):
            continue
        s = cjk(b[off+w:off+w+L])
        if s and sum(1 for c in s if '\u4e00' <= c <= '\u9fff') >= 1:
            out.append((w, L, s))
    return out

buf = io.StringIO()
buf.write('文件 %s  size=%d\n\n' % (P, len(d)))
buf.write('== 前 400 字节逐字节注解 ==\n')
pos = 0
end = min(len(d), 400)
while pos < end:
    hits = find_str(d, pos)
    if hits:
        w, L, s = hits[0]
        buf.write('%08X  [len%d=%d] %r\n' % (pos, w*8, L, s))
        pos += w + L
    else:
        buf.write('%08X  %02X\n' % (pos, d[pos]))
        pos += 1

# 全文件扫描：统计 4字节长度前缀串 与 1字节长度前缀串 命中数
n1 = n4 = 0
total_cjk_bytes = 0
pos = 0
spans = []
while pos < len(d):
    hits = find_str(d, pos)
    if hits:
        # 优先 4 字节（更可能是真字段）
        h = sorted(hits, key=lambda x: -x[0])[0]
        w, L, s = h
        spans.append((pos, w, L, s))
        total_cjk_bytes += L
        if w == 1:
            n1 += 1
        else:
            n4 += 1
        pos += w + L
    else:
        pos += 1
buf.write('\n== 全文件扫描 ==\n')
buf.write('  4字节长度前缀串: %d 个\n  1字节长度前缀串: %d 个\n  串字节总量: %d / %d (%.1f%%)\n'
          % (n4, n1, total_cjk_bytes, len(d), 100.0*total_cjk_bytes/len(d)))
buf.write('  前 20 个 4字节串:\n')
for sp in [x for x in spans if x[1] == 4][:20]:
    buf.write('    @%08X len=%3d %r\n' % (sp[0], sp[2], sp[3]))

txt = buf.getvalue()
open(os.path.join(OUT, 'dat_annotate.txt'), 'w', encoding='utf-8').write(txt)
print(txt[:6000])
