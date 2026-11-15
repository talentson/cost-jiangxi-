# -*- coding: utf-8 -*-
"""2024 清单数据.dat 容器探针：熵、解压尝试、同库其它文件对比。"""
import os, zlib, bz2, lzma, math, io
from collections import Counter

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\清单库\工程量清单项目计量标准(2024-江西)\数据"
OUT = r"D:\dsh\计价软件\out"
P = os.path.join(ROOT, '清单数据.dat')

d = open(P, 'rb').read()
def ent(b):
    if not b: return 0.0
    c = Counter(b); n = len(b)
    return -sum(v/n*math.log2(v/n) for v in c.values())

buf = io.StringIO()
buf.write('size=%d\n' % len(d))
buf.write('head64=%s\n' % d[:64].hex(' '))
buf.write('ent head256=%.3f  ent body=%.3f\n' % (ent(d[:256]), ent(d[64:])))
buf.write('12/77/77/.. 位置: %s\n' % [i for i in range(64, 128)])

# 逐偏移尝试解压
res = []
for off in range(0, 4096):
    seg = d[off:]
    for name, fn in (('zlib', lambda x: zlib.decompress(x)),
                     ('deflate', lambda x: zlib.decompress(x, -15)),
                     ('gzip', lambda x: zlib.decompress(x, 31)),
                     ('bz2', bz2.decompress),
                     ('lzma', lzma.decompress)):
        try:
            o = fn(seg)
            if len(o) > 100:
                res.append((off, name, len(o), o[:48]))
        except Exception:
            pass
    if len(res) > 5:
        break
buf.write('解压命中: %s\n' % res[:5])

# 找可读 GBK 长串（若某段是明文）
import re
hits = []
for m in re.finditer(rb'(?:[\xb0-\xf7][\xa1-\xfe]){4,}', d):
    try:
        s = m.group().decode('gbk')
    except Exception:
        continue
    hits.append((m.start(), s))
buf.write('GBK 长串(>=4字) 命中 %d 个\n' % len(hits))
for h in hits[:10]:
    buf.write('  @%d %r\n' % h)

# 同库 index 的尾部字段抽样（2024 是否也变）
print(buf.getvalue())
open(os.path.join(OUT, 'probe2024.txt'), 'w', encoding='utf-8').write(buf.getvalue())
