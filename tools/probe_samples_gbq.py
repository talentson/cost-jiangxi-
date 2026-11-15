# -*- coding: utf-8 -*-
"""验证 GBQ4/GBQ6/GBQ7 内层是否都有 zlib 对象流（判定 B 型容器可读性）。"""
import os, glob, zipfile, zlib, struct, io, collections

OUT = r"D:\dsh\计价软件\_recon"
S = r"D:\dsh\计价软件\samples\GBQ样本"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def zlibs(b):
    out = []
    for i in range(len(b) - 1):
        if b[i] == 0x78 and b[i + 1] in (0x01, 0x9c, 0xda):
            try:
                o = zlib.decompressobj(15)
                r = o.decompress(b[i:]) + o.flush()
                if o.eof and len(r) > 8:
                    out.append((i, len(r)))
            except Exception:
                continue
    return out

files = sorted(glob.glob(os.path.join(S, "**", "*.GBQ4"), recursive=True) +
               glob.glob(os.path.join(S, "**", "*.GBQ6"), recursive=True) +
               glob.glob(os.path.join(S, "**", "*.gbq4"), recursive=True) +
               glob.glob(os.path.join(S, "**", "*.gbq6"), recursive=True))
p("样本文件 =", len(files))

# 每个版本取前 3 个 + 全量统计
byver = collections.defaultdict(list)
for f in files:
    ext = os.path.splitext(f)[1].lower()
    byver.setdefault("GBQ6" if "6" in ext else "GBQ4", []).append(f)

for ver, fs in byver.items():
    p("")
    p("########## %s  共 %d 个" % (ver, len(fs)))
    for fp in fs[:4]:
        try:
            z = zipfile.ZipFile(fp)
        except Exception as e:
            p("  %-40s 非 ZIP: %s" % (os.path.basename(fp), e)); continue
        p("  == %s  条目 %d" % (os.path.basename(fp), len(z.namelist())))
        for i in z.infolist():
            if i.file_size == 0:
                continue
            try:
                d = z.read(i.filename)
            except Exception as e:
                p("     %-30s 读取失败(加密)" % i.filename); continue
            ver_word = struct.unpack_from("<I", d, 14)[0] if d[:13] == b"\x0dGSPModel Fi" else None
            zs = zlibs(d)
            head = d[:20].hex(" ")
            p("     %-30s size=%-7d magic=%-8s ver0x0e=%-4s zlib流=%-3d 解压=%-7d head=%s" % (
                i.filename, len(d), d[:4].hex(), ver_word,
                len(zs), sum(x[1] for x in zs), head))

open(os.path.join(OUT, "samples_container.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten samples_container.txt")
