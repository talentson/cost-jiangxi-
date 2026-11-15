# -*- coding: utf-8 -*-
"""GBQ7 内层 'GSPModel File' 容器探针：定位头字段、试 zlib/deflate/7z、找明文 XML 片段。"""
import os, zlib, struct, io, re, lzma

DST = r"D:\dsh\计价软件\out\GBQ7"
OUT = r"D:\dsh\计价软件\out"
FILES = ['GSPFiles/Bid.GSP', 'GSPFiles/BidEditorGBQ.GSP', 'GSPFiles/FuncData.GSP',
         'GSPFiles/GBQ_4.GSP', 'GSPFiles/Config.GSP']

buf = io.StringIO()
for rel in FILES:
    p = os.path.join(DST, rel.replace('/', os.sep))
    b = open(p, 'rb').read()
    buf.write('\n######## %s  size=%d\n' % (rel, len(b)))
    buf.write('head 48: %s\n' % b[:48].hex(' '))
    if b[:14] == b'\rGSPModel File' or b[:1] == b'\x0d' and b[1:14] == b'GSPModel File':
        # 跳过 1 字节长度 + 13 字符
        off = 14
        fields = struct.unpack_from('<IIII', b, off)
        buf.write('  头字段 @14: %s\n' % (['%d(0x%X)' % (f, f) for f in fields],))
        cand = [14, 18, 22, 26, 30, 32, 34]
        for c in cand:
            seg = b[c:]
            for name, fn, kw in (('zlib', zlib.decompress, {}),
                                 ('deflate', zlib.decompress, {'wbits': -15}),
                                 ('gzip', zlib.decompress, {'wbits': 31})):
                try:
                    o = fn(seg, **kw) if kw else fn(seg)
                    if len(o) > 200:
                        buf.write('  解压命中 @%d %s -> %d bytes\n    %r\n' % (c, name, len(o), o[:200]))
                except Exception:
                    pass
            try:
                o = lzma.decompress(seg)
                if len(o) > 200:
                    buf.write('  解压命中 @%d lzma -> %d\n' % (c, len(o)))
            except Exception:
                pass
    # 全文件搜 明文 XML 片段
    for pat in (b'<?xml', b'GSPModel', b'<o:Table', b'<o:Database', b'</'):
        idx = [m.start() for m in re.finditer(re.escape(pat), b)][:5]
        if idx:
            buf.write('  含 %r 于 %s\n' % (pat, idx))
    # 7z 探测
    if b'7z\xbc\xaf\x27\x1c' in b:
        buf.write('  含 7z 魔数 @ %d\n' % b.find(b'7z\xbc\xaf\x27\x1c'))

txt = buf.getvalue()
open(os.path.join(OUT, 'gbq7_inner_probe.txt'), 'w', encoding='utf-8').write(txt)
print(txt[:6000])
