# -*- coding: utf-8 -*-
"""P0 任务2/3：GSP / GBQ7 容器识别（只读，不解授权算法）。"""
import os, struct, zlib, math, collections, zipfile, glob, io

OUT = r"D:\dsh\计价软件\_recon"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def entropy(b):
    if not b:
        return 0.0
    c = collections.Counter(b)
    n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c.values())

def try_zlib(b, off):
    for wbits in (15, -15, 31):
        try:
            o = zlib.decompressobj(wbits)
            out = o.decompress(b[off:off + 200000])
            if len(out) > 16:
                return wbits, out[:80]
        except Exception:
            pass
    return None

p("########## A. GBQ7 工程文件（ZIP 容器）")
gbqs = sorted(glob.glob(r"D:\Program Files\Glodon\GCCP\7.0-X64\Construction\Regions\JiangXi\GYS\*.GBQ7"))
for fp in gbqs:
    p("")
    p("=== %s  size=%d" % (os.path.basename(fp), os.path.getsize(fp)))
    try:
        z = zipfile.ZipFile(fp)
    except Exception as e:
        p("  非可读 ZIP: %s" % e); continue
    p("  条目数 = %d" % len(z.namelist()))
    p("  %-34s %10s %10s %6s %s" % ("name", "usize", "csize", "method", "encrypted"))
    for i in z.infolist():
        n = i.filename
        try:
            n2 = n.encode("cp437").decode("gbk")
        except Exception:
            n2 = n
        p("  %-34s %10d %10d %6d %s" % (n2, i.file_size, i.compress_size, i.compress_type,
                                         "YES" if (i.flag_bits & 1) else "no"))
    # 试读明文条目
    plain = 0
    for i in z.infolist():
        if i.flag_bits & 1:
            continue
        try:
            data = z.read(i.filename)
            plain += 1
        except Exception as e:
            p("   读失败 %s: %s" % (i.filename, e))

p("")
p("########## B. 数据库内 GSP 容器")
gsp = []
for root in [r"D:\Program Files\Glodon\数据库30.0\江西\定额库",
             r"D:\Program Files\Glodon\数据库30.0\江西\清单库"]:
    gsp += glob.glob(os.path.join(root, "**", "*.GSP"), recursive=True)
# 只取每类代表，避免海量输出
seen_names = {}
for f in gsp:
    b = os.path.basename(f)
    seen_names.setdefault(b, []).append(f)
p("  GSP 文件总数 = %d，不同文件名 = %d" % (len(gsp), len(seen_names)))
p("  %-26s %-8s %-8s %-10s %-8s %s" % ("file", "size", "magic", "payload熵", "mod16", "判定"))
for name in sorted(seen_names):
    f = seen_names[name][0]
    d = open(f, "rb").read()
    magic = d[:4].hex()
    if d[:4] == b"\x00\x00\x00\x01":
        pay = d[20:]
        ent = entropy(pay[:200000])
        verdict = "GSP容器"
        zr = try_zlib(d, 20) or try_zlib(d, 4)
        if zr:
            verdict = "GSP+zlib(wbits=%d)" % zr[0]
        if d[:2] == b"PK":
            verdict = "ZIP"
        p("  %-26s %-8d %-8s %-10.3f %-8d %s" % (name, len(d), magic, ent, len(pay) % 16, verdict))
    elif d[:5] == b"<?xml":
        p("  %-26s %-8d %-8s %-10s %-8s %s" % (name, len(d), magic, "-", "-", "XML 明文"))
    elif d[:2] == b"PK":
        try:
            z = zipfile.ZipFile(io.BytesIO(d))
            enc = any(i.flag_bits & 1 for i in z.infolist())
            p("  %-26s %-8d %-8s %-10s %-8s %s" % (name, len(d), magic, "-", "-",
                                                   "ZIP(%d 条, %s)" % (len(z.namelist()), "加密" if enc else "明文")))
        except Exception as e:
            p("  %-26s %-8d %-8s %-10s %-8s ZIP坏:%s" % (name, len(d), magic, "-", "-", e))
    else:
        p("  %-26s %-8d %-8s %-10s %-8s %s" % (name, len(d), magic, entropy(d[:100000]), len(d) % 16, "未知"))

p("")
p("########## C. GSP 头 20 字节逐文件对照（前 8 个）")
for name in sorted(seen_names)[:8]:
    f = seen_names[name][0]
    d = open(f, "rb").read(20)
    p("  %-26s %s" % (name, d.hex(" ")))

p("")
p("########## D. 费率文件 GSP 定位")
fee = glob.glob(r"D:\Program Files\Glodon\数据库30.0\江西\**\费率文件_*.GSP", recursive=True)
for f in fee:
    d = open(f, "rb").read()
    p("  %-60s %8d magic=%s sig16=%s" % (f.replace(r"D:\Program Files\Glodon\数据库30.0\江西", ""),
                                          len(d), d[:4].hex(), d[4:20].hex()))

p("")
p("########## E. 明文 GSP/TBL 判定")
for f in glob.glob(r"D:\Program Files\Glodon\数据库30.0\江西\**\*.TBL", recursive=True)[:12]:
    d = open(f, "rb").read(64)
    p("  %-40s %s" % (os.path.basename(f), d[:48]))

open(os.path.join(OUT, "container_probe.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten container_probe.txt")
