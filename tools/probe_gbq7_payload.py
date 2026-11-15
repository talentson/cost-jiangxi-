# -*- coding: utf-8 -*-
"""P0 任务2：GBQ7 内层 <GSPModel File> 容器结构 + base64 载荷解码试压。"""
import os, struct, base64, zlib, re, binascii, glob

OUT = r"D:\dsh\计价软件\_recon"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def analyze(path, label):
    d = open(path, "rb").read()
    p("")
    p("=== %s  size=%d" % (label, len(d)))
    if not d.startswith(b"\rGSPModel File"):
        p("    非 <GSPModel File> 容器，head=%s" % d[:32].hex(" "))
        return
    p("    魔数 = %r (13 字节)" % d[:13].decode("ascii"))
    ver = struct.unpack_from("<I", d, 13)[0]
    p("    0x000d u32 = %d (0x%x)  ← 疑为头长/版本" % (ver, ver))
    a = struct.unpack_from("<I", d, 17)[0]
    b = struct.unpack_from("<I", d, 21)[0]
    c = struct.unpack_from("<I", d, 25)[0]
    p("    0x0011 u32 = %d (0x%x)" % (a, a))
    p("    0x0015 u32 = %d (0x%x)  ← 疑为数据区起点" % (b, b))
    p("    0x0019 u32 = %d (0x%x)" % (c, c))
    # 找第一个 base64 长串起点
    m = re.search(rb"[A-Za-z0-9+/]{200,}={0,2}", d)
    if not m:
        p("    未找到长 base64 串"); return
    s0, s1 = m.start(), m.end()
    p("    base64 长串: 起=0x%x(%d) 止=0x%x(%d) 长度=%d" % (s0, s0, s1, s1, s1 - s0))
    b64 = d[s0:s1]
    pad = (-len(b64)) % 4
    try:
        raw = base64.b64decode(b64 + b"=" * pad)
    except Exception as e:
        p("    base64 解码失败: %s" % e); return
    p("    解码后 = %d 字节, head=%s" % (len(raw), raw[:48].hex(" ")))
    # 试 zlib
    for wb in (15, -15, 31):
        try:
            raw_out = zlib.decompress(raw, wb)
            p("    ★ zlib 解压成功 wbits=%d -> %d 字节, head=%r" % (wb, len(raw_out), raw_out[:60]))
            break
        except Exception:
            pass
    else:
        p("    zlib/raw-deflate 解压均失败（不是纯压缩，应是加密后 base64）")
    # 残余尾部
    tail = d[s1:]
    p("    尾部长度 = %d, head=%s" % (len(tail), tail[:32].hex(" ")))
    # 尾部是否 u32 索引
    if len(tail) >= 16:
        p("    尾部前 4 个 u32 = %s" % [struct.unpack_from("<I", tail, i * 4)[0] for i in range(4)])

p("########## A. GBQ7 内层容器")
for f in sorted(glob.glob(os.path.join(r"D:\dsh\计价软件\_recon\gbq7\模板工程_一般计税", "*"))):
    analyze(f, os.path.basename(f))

p("")
p("########## B. 数据库 GSP 容器（00000001 族）同类判定")
import math, collections
def entropy(b):
    if not b: return 0
    c = collections.Counter(b); n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c.values())
for f in [r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\费率文件_增值税.GSP",
          r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\子目基本数据.GSP",
          r"D:\Program Files\Glodon\数据库30.0\江西\清单库\工程量清单项目计量规范(2013-江西)\数据\清单基本信息.GSP"]:
    d = open(f, "rb").read()
    sig = d[4:20]
    p("")
    p("=== %s  size=%d" % (os.path.basename(f), len(d)))
    p("    magic=%s  16B 标识 hex=%s ascii=%r" % (d[:4].hex(), sig.hex(), sig))
    pay = d[20:]
    p("    载荷 %d 字节, 熵=%.3f, mod16=%d" % (len(pay), entropy(pay[:400000]), len(pay) % 16))
    # 是否有 base64 长串
    m = re.search(rb"[A-Za-z0-9+/]{100,}={0,2}", pay)
    p("    载荷内 base64 长串: %s" % ("有 @0x%x" % m.start() if m else "无"))
    p("    载荷头 32 字节 = %s" % pay[:32].hex(" "))
    p("    载荷尾 32 字节 = %s" % pay[-32:].hex(" "))
    # 试 zlib
    ok = False
    for wb in (15, -15, 31):
        try:
            o = zlib.decompressobj(wb).decompress(pay[:100000])
            if len(o) > 16:
                p("    ★ zlib wbits=%d -> %r" % (wb, o[:60])); ok = True; break
        except Exception:
            pass
    if not ok:
        p("    zlib 解压失败 → 加密或非标准容器")

open(os.path.join(OUT, "gbq7_payload.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten gbq7_payload.txt")
