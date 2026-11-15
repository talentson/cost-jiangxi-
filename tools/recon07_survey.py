# -*- coding: utf-8 -*-
"""P0 侦察 7：全序列普查 + 清单库结构 + 分册索引条数。"""
import os, struct, glob, re, collections

DB = r"D:\Program Files\Glodon\数据库30.0\江西"
OUT = r"D:\dsh\计价软件\_recon"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def double_hits(path, lo=1e-4, hi=1e6, maxrepr=12):
    d = open(path, "rb").read()
    n = 0
    for i in range(0, len(d) - 8):
        v = struct.unpack_from("<d", d, i)[0]
        if v != v: continue
        if (lo <= v <= hi) or (-hi <= v <= -lo):
            if len(repr(v)) <= maxrepr:
                n += 1
    return n, len(d)

def zipenc(path):
    d = open(path, "rb").read(4)
    if d != b"PK\x03\x04":
        return "notzip"
    with open(path, "rb") as f:
        f.seek(6)
        flags = struct.unpack("<H", f.read(2))[0]
    return "zip-encrypted" if flags & 1 else "zip-plain"

p("########## A. 全序列普查")
for dbdir in ["江西2001序列定额", "江西2004序列定额", "江西2017序列定额", "人防2013序列定额"]:
    root = os.path.join(DB, "定额库", dbdir, "定额库")
    if not os.path.isdir(root):
        p("  [缺] %s" % dbdir); continue
    for bk in sorted(os.listdir(root)):
        dat = os.path.join(root, bk, "数据")
        if not os.path.isdir(dat):
            continue
        def f(n):
            return os.path.join(dat, n)
        line = "  %-18s %-52s" % (dbdir, bk)
        for key in ["子目数据.dat", "人材机数据.dat", "标准换算数据.dat"]:
            if os.path.exists(f(key)):
                n, sz = double_hits(f(key))
                line += " | %s sz=%d dbl=%d" % (key.replace("数据", "").replace(".dat", ""), sz, n)
            else:
                line += " | %s 无" % key.replace("数据", "").replace(".dat", "")
        for key in ["子目数据.datEx", "子目索引.IndexEx"]:
            if os.path.exists(f(key)):
                line += " %s=%s" % (key, zipenc(f(key)))
        p(line)

p("\n########## B. 清单库结构")
for cl in ["人民防空工程工程量清单计价规范(2015-江西)", "工程量清单项目计量标准(2024-江西)", "工程量清单项目计量规范(2013-江西)"]:
    dd = os.path.join(DB, "清单库", cl, "数据")
    p("  == %s" % cl)
    if not os.path.isdir(dd):
        p("     无数据目录"); continue
    for fn in ["清单索引.Index", "清单数据.dat", "清单基本信息.GSP", "专业对应表.TBL"]:
        fp = os.path.join(dd, fn)
        p("     %-18s %s" % (fn, "%d bytes"%os.path.getsize(fp) if os.path.exists(fp) else "无"))

p("\n########## C. 清单索引.Index 头 0x180")
fp = os.path.join(DB, "清单库", "工程量清单项目计量规范(2013-江西)", "数据", "清单索引.Index")
d = open(fp, "rb").read()
for i in range(0, min(0x180, len(d)), 16):
    chunk = d[i:i+16]
    p("  %06x  %s  |%s|" % (i, chunk.hex(" ").ljust(47), "".join(chr(c) if 32 <= c < 127 else "." for c in chunk)))
p("  size=%d" % len(d))

p("\n########## D. 清单数据.dat 头 0x180")
fp = os.path.join(DB, "清单库", "工程量清单项目计量规范(2013-江西)", "数据", "清单数据.dat")
d = open(fp, "rb").read()
for i in range(0, min(0x180, len(d)), 16):
    chunk = d[i:i+16]
    p("  %06x  %s  |%s|" % (i, chunk.hex(" ").ljust(47), "".join(chr(c) if 32 <= c < 127 else "." for c in chunk)))
p("  size=%d" % len(d))

open(os.path.join(OUT, "recon07.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten recon07.txt")
