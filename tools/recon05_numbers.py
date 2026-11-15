# -*- coding: utf-8 -*-
"""P0 侦察 5：stride-1 double/float 扫描 + 人材机记录结构 + 记录计数。"""
import os, struct, re, collections

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据"
OUT = r"D:\dsh\计价软件\_recon"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def scan_doubles(d, lo=1e-4, hi=1e6, maxrepr=10, limit=20):
    hits = []
    n = 0
    for i in range(0, len(d) - 8):
        v = struct.unpack_from("<d", d, i)[0]
        if v != v: continue
        if lo <= v <= hi or -hi <= v <= -lo:
            s = repr(v)
            if len(s) <= maxrepr:
                n += 1
                if len(hits) < limit:
                    hits.append((i, v, d[i:i+8].hex()))
    return n, hits

p("########## A. stride-1 double 扫描")
for fn in ["人材机数据.dat", "子目数据.dat", "标准换算数据.dat", "清单数据.dat"]:
    fp = os.path.join(BASE, fn)
    if not os.path.exists(fp):
        p("  %s MISSING" % fn); continue
    d = open(fp, "rb").read()
    n, hits = scan_doubles(d)
    p("  %-16s size=%-9d double_hits=%-7d" % (fn, len(d), n))
    for h in hits[:8]:
        p("       off=0x%-7x val=%-14r bytes=%s" % h)

p("\n########## B. 记录计数（锚点）")
d = open(os.path.join(BASE, "子目数据.dat"), "rb").read()
m = open(os.path.join(BASE, "人材机数据.dat"), "rb").read()
p("  子目数据: '#1=-1&' 出现 =", d.count(b"#1=-1&"))
p("  子目数据: '10m3' 出现 =", d.count(b"10m3"))
p("  子目数据: '#1=' 出现 =", d.count(b"#1="))
pat = re.compile(rb"\x23\x31\x3d\x2d\x31\x26([A-Za-z0-9+/]{12}=)\x7c\x32\x3d\x2d\x31\x26\1")
ids = [(mm.start(), mm.group(1).decode()) for mm in pat.finditer(d)]
p("  子目数据: 对称 id 锚点数 =", len(ids), "前3:", ids[:3])
u = collections.Counter()
for _, v in ids:
    u[v] += 1
p("  唯一 id 数 =", len(u), " 重复最多:", u.most_common(3))

p("\n########## C. 人材机数据.dat 结构（逐字节标注前 0x200）")
seg = m[:0x200]
i = 0
lines = []
while i < len(seg):
    # 尝试 u8 len + 可打印串
    ln = seg[i]
    if 1 <= ln <= 60 and i + 1 + ln <= len(seg):
        cand = seg[i+1:i+1+ln]
        try:
            s = cand.decode("gbk")
            if all(32 <= ord(c) < 127 or ord(c) > 127 for c in s):
                lines.append("  0x%04x  str(%d) = %r" % (i, ln, s))
                i += 1 + ln
                continue
        except Exception:
            pass
    # int32
    if i + 4 <= len(seg):
        v = struct.unpack_from("<i", seg, i)[0]
        if -1 <= v <= 1:
            lines.append("  0x%04x  int32 = %d" % (i, v))
            i += 4
            continue
    lines.append("  0x%04x  raw = %02x" % (i, seg[i]))
    i += 1
p("\n".join(lines[:80]))

open(os.path.join(OUT, "recon05.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten recon05.txt")
