# -*- coding: utf-8 -*-
"""GSP 二进制容器探针：熵、差分（同结构文件 XOR）、压缩/加密判定。
输出 out/gsp_probe.txt
"""
import os, zlib, bz2, lzma, math, io

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西"
OUT = r"D:\dsh\计价软件\out"

def read(rel):
    p = os.path.join(ROOT, rel)
    return open(p, 'rb').read()

def entropy(b):
    if not b:
        return 0.0
    from collections import Counter
    c = Counter(b)
    n = len(b)
    return -sum(v/n * math.log2(v/n) for v in c.values())

def try_decompress(b, tag):
    res = []
    for off in (0, 4, 20):
        d = b[off:]
        for name, fn in (('zlib', lambda x: zlib.decompress(x)),
                         ('raw-deflate', lambda x: zlib.decompress(x, -15)),
                         ('gzip', lambda x: zlib.decompress(x, 31)),
                         ('bz2', bz2.decompress),
                         ('lzma', lzma.decompress)):
            try:
                o = fn(d)
                if o:
                    res.append((tag, off, name, len(o), o[:40]))
            except Exception:
                pass
    return res

PAIRS = [
    (r"定额库\江西2017序列定额\费率文件_增值税.GSP",
     r"定额库\江西2017序列定额\费率文件_增值税_3.5.GSP"),
    (r"定额库\江西2017序列定额\费率文件_简易计税.GSP",
     r"定额库\江西2017序列定额\费率文件_简易计税_3.5.GSP"),
]

SINGLES = [
    r"定额库\江西2017序列定额\费率文件_增值税.GSP",
    r"定额库\江西2017序列定额\费率文件_简易计税.GSP",
    r"定额库\江西2017序列定额\税改文件.GSP",
    r"清单库\工程量清单项目计量规范(2013-江西)\数据\清单基本信息.GSP",
    r"清单库\工程量清单项目计量标准(2024-江西)\数据\清单基本信息.GSP",
    r"清单库\工程量清单项目计量规范(2013-江西)\GCLBQData.GSP",
    r"定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\子目基本数据.GSP",
    r"定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\费率信息.GSP",
]

buf = io.StringIO()

buf.write("== 单文件 ================\n")
for rel in SINGLES:
    b = read(rel)
    body = b[20:]
    buf.write("\n%s\n  size=%d ent_head=%0.3f ent_body=%0.3f zeros_body=%d/%d\n"
              % (rel, len(b), entropy(b[:256]), entropy(body),
                 body.count(0), len(body)))
    buf.write("  ident=%s\n" % b[4:20].hex())
    hits = try_decompress(b, 'file')
    buf.write("  decompress: %s\n" % (hits[:3] if hits else 'None'))
    # 单字节 XOR 探测：找 78 9C / PK / <?xml
    found = []
    for k in range(1, 256):
        x = bytes(c ^ k for c in body[:16])
        if x[:2] in (b'\x78\x9c', b'PK', b'\x1f\x8b') or x.startswith(b'<?xm') or x.startswith(b'<GSP'):
            found.append((k, x))
    buf.write("  1-byte XOR hits: %s\n" % (found[:3] if found else 'None'))
    # 头部 32 字节
    buf.write("  body[:32]=%s\n" % body[:32].hex())

buf.write("\n== 同尺寸差分（XOR 后统计零字节）================\n")
for a, c in PAIRS:
    ba, bc = read(a), read(c)
    ident_same = ba[4:20] == bc[4:20]
    n = min(len(ba), len(bc))
    xa = ba[20:n]; xc = bc[20:n]
    zeros = sum(1 for i in range(len(xa)) if xa[i] == xc[i])
    diff_pos = [i for i in range(len(xa)) if xa[i] != xc[i]]
    buf.write("\n%s\n  vs %s\n  size %d/%d ident_same=%s 相同字节=%d/%d (%.1f%%)\n"
              % (a, c, len(ba), len(bc), ident_same, zeros, len(xa), 100.0*zeros/max(1,len(xa))))
    buf.write("  差异位置前20: %s\n" % diff_pos[:20])
    if zeros > len(xa) * 0.5:
        # 差异片段明文
        for i in diff_pos[:10]:
            buf.write("   diff@%d: %02X vs %02X\n" % (i, xa[i], xc[i]))

txt = buf.getvalue()
open(os.path.join(OUT, 'gsp_probe.txt'), 'w', encoding='utf-8').write(txt)
print(txt[:6000])
