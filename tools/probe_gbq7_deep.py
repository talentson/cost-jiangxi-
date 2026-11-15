# -*- coding: utf-8 -*-
"""GBQ7 内层容器深挖：头部字段、base64/二进制边界、压缩算法试解、载荷统计特征。"""
import os, struct, base64, zlib, bz2, lzma, collections, math, re, glob

OUT = r"D:\dsh\计价软件\_recon"
G = os.path.join(OUT, "gbq7", "模板工程_一般计税")
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def entropy(b):
    if not b: return 0
    c = collections.Counter(b); n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c.values())

def try_decomp(b, label):
    hits = []
    for name, fn in [("zlib", lambda x: zlib.decompress(x, 15)),
                     ("deflate-raw", lambda x: zlib.decompress(x, -15)),
                     ("gzip", lambda x: zlib.decompress(x, 31)),
                     ("bz2", bz2.decompress),
                     ("lzma", lzma.decompress)]:
        try:
            o = fn(b)
            if o:
                hits.append((name, len(o), o[:60]))
        except Exception:
            pass
    # 宽容模式：解压前 N KB 也接受
    for wb in (15, -15, 31):
        try:
            o = zlib.decompressobj(wb).decompress(b[:200000])
            if len(o) > 100:
                hits.append(("zlib-partial(wbits=%d)" % wb, len(o), o[:60]))
        except Exception:
            pass
    return hits

def parse_header(d, label):
    p("")
    p("=== %s  size=%d" % (label, len(d)))
    magic = d[:14]
    p("  魔数 14B = %r" % magic.decode("latin1"))
    f = [struct.unpack_from("<I", d, 14 + 4 * i)[0] for i in range(4)]
    p("  0x0e u32 A=%d (0x%x)" % (f[0], f[0]))
    p("  0x12 u32 B=%d (0x%x)   B==size? %s" % (f[1], f[1], f[1] == len(d)))
    p("  0x16 u32 C=%d (0x%x)   size-C=%d" % (f[2], f[2], len(d) - f[2]))
    p("  0x1a u32 D=%d (0x%x)" % (f[3], f[3]))
    p("  C + D - 247 = %d  (==size? %s)" % (f[2] + f[3] - 247, f[2] + f[3] - 247 == len(d)))
    return f

def find_b64(d):
    """最长连续 base64 可打印串（允许至少 1000 字符）"""
    best = None
    for m in re.finditer(rb"[A-Za-z0-9+/]{1000,}={0,2}", d):
        if best is None or len(m.group()) > len(best.group()):
            best = m
    return best

def stats(b, label):
    p("  [%s] len=%d 熵=%.3f" % (label, len(b), entropy(b[:400000])))
    # 16 字节块重复（ECB/块加密迹象）
    blocks = collections.Counter(b[i:i + 16] for i in range(0, len(b) - 16, 16))
    rep = sum(1 for k, v in blocks.items() if v > 1)
    p("    16B 块总数=%d 重复块种类=%d" % (len(blocks), rep))
    # 同余位 字节分布均匀性（XOR 流密钥无结构，块加密也无；仅作记录）
    for mod in (8, 16):
        groups = [collections.Counter(b[i::mod][:20000]) for i in range(mod)]
        ent = [entropy(bytes(range(256)) if False else b"") for _ in ()]
    p("    头 32B = %s" % b[:32].hex(" "))
    p("    尾 32B = %s" % b[-32:].hex(" "))
    # 尾部当 u32 数组
    if len(b) >= 32:
        p("    尾 8 个 u32 = %s" % [struct.unpack_from("<I", b, len(b) - 32 + 4 * i)[0] for i in range(8)])

for fn in ["GSPFiles_GBQ_4.GSP", "GSPFiles_Bid.GSP", "GSPFiles_BidEditorGBQ.GSP", "GSPFiles_FuncData.GSP"]:
    fp = os.path.join(G, fn)
    if not os.path.exists(fp):
        continue
    d = open(fp, "rb").read()
    f = parse_header(d, fn)
    m = find_b64(d)
    if not m:
        p("  无长 base64 串"); continue
    s0, s1 = m.start(), m.end()
    p("  base64 段: [0x%x, 0x%x) 长=%d" % (s0, s1, s1 - s0))
    p("    段前 24B = %s" % d[max(0, s0 - 24):s0].hex(" "))
    p("    段后 24B = %s" % d[s1:s1 + 24].hex(" "))
    b64 = m.group()
    raw = base64.b64decode(b64 + b"=" * ((-len(b64)) % 4))
    p("  base64 解码 = %d 字节" % len(raw))
    hits = try_decomp(raw, "b64-decoded")
    p("    b64 解码体试解压: %s" % (hits if hits else "全部失败"))
    tail = d[s1:]
    p("  段后二进制区: [0x%x, 0x%x) 共 %d 字节" % (s1, len(d), len(tail)))
    stats(tail, "binary-region")
    hits2 = try_decomp(tail, "binary")
    p("    试解压: %s" % (hits2 if hits2 else "全部失败"))
    # 头部到 base64 之间（含 u16 表）
    mid = d[0x22:s0]
    p("  u16 表区 [0x22, 0x%x) 共 %d 字节 = %d 个 u16: %s" % (
        s0, len(mid), len(mid) // 2, [struct.unpack_from("<H", mid, i * 2)[0] for i in range(min(20, len(mid) // 2))]))
    # 末尾区（C 之后）
    if 0 < f[2] < len(d):
        tailidx = d[f[2]:]
        p("  C=0x%x 起 %d 字节, 头 48B=%s" % (f[2], len(tailidx), tailidx[:48].hex(" ")))
        p("    当 u32 前 8 个 = %s" % [struct.unpack_from("<I", tailidx, 4 * i)[0] for i in range(min(8, len(tailidx) // 4))])

open(os.path.join(OUT, "gbq7_deep.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten gbq7_deep.txt")
