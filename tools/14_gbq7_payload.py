# -*- coding: utf-8 -*-
"""GBQ7 'GSPModel File' 载荷：验证是否 UTF-16 存储的字节流，并抽出偶数位字节再试解压。"""
import os, zlib, io, math
from collections import Counter

DST = r"D:\dsh\计价软件\out\GBQ7"
OUT = r"D:\dsh\计价软件\out"
FILES = ['GSPFiles/Bid.GSP', 'GSPFiles/BidEditorGBQ.GSP', 'GSPFiles/GBQ_4.GSP', 'GSPFiles/FuncData.GSP']

def ent(b):
    if not b: return 0.0
    c = Counter(b); n = len(b)
    return -sum(v/n*math.log2(v/n) for v in c.values())

buf = io.StringIO()
for rel in FILES:
    p = os.path.join(DST, rel.replace('/', os.sep))
    b = open(p, 'rb').read()
    body = b[34:]
    buf.write('\n######## %s  size=%d  body@34=%d\n' % (rel, len(b), len(body)))
    # 检查奇数字节为 0 的比例（随机抽样）
    n = len(body) // 2
    odd_zero = sum(1 for i in range(0, min(len(body), 200000), 2) if body[i+1] == 0)
    buf.write('  奇数位为0 的比例: %d/%d\n' % (odd_zero, min(len(body), 200000)//2))
    # 抽偶数位字节
    raw = bytes(body[i] for i in range(0, len(body) - 1, 2))
    buf.write('  偶数位抽出 %d 字节, 熵=%.3f\n' % (len(raw), ent(raw)))
    buf.write('  raw head: %s\n' % raw[:48].hex(' '))
    buf.write('  raw 可打印比例: %.1f%%\n' % (100.0*sum(1 for c in raw[:20000] if 32 <= c < 127)/20000))
    ok = 0
    for off in (0, 2, 4, 8, 16, 32):
        try:
            o = zlib.decompress(raw[off:])
            if len(o) > 100:
                buf.write('  zlib raw[%d:] -> %d bytes: %r\n' % (off, len(o), o[:120])); ok += 1
        except Exception:
            pass
        try:
            o = zlib.decompress(raw[off:], -15)
            if len(o) > 100:
                buf.write('  raw-deflate raw[%d:] -> %d bytes: %r\n' % (off, len(o), o[:120])); ok += 1
        except Exception:
            pass
    # 直接对 body 试 UTF-16 解码看开头
    try:
        s = body[:200].decode('utf-16-le', 'replace')
        buf.write('  body as utf16le: %r\n' % s)
    except Exception as e:
        buf.write('  utf16 fail %r\n' % e)
    # 尾部 128 字节
    buf.write('  tail128: %s\n' % b[-128:].hex(' '))
    try:
        buf.write('  tail as gbk: %r\n' % b[-256:].decode('gbk', 'replace'))
    except Exception:
        pass

txt = buf.getvalue()
open(os.path.join(OUT, 'gbq7_payload_probe.txt'), 'w', encoding='utf-8').write(txt)
print(txt)
