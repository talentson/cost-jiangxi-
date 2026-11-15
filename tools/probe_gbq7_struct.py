# -*- coding: utf-8 -*-
"""GBQ7 内层结构解析：标签流 + UTF-16 串 + 明文数值 + base64 段性质。"""
import os, struct, zlib, re, collections, base64

OUT = r"D:\dsh\计价软件\_recon"
OUTD = os.path.join(OUT, "gbq7_decomp")
G = os.path.join(OUT, "gbq7", "模板工程_一般计税")
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

os.makedirs(OUTD, exist_ok=True)
TAGS = [b"_DB_SCHEMA_", b"_TABLE_SCHEMA_", b"_DATA_STREAM_", b"_DATA_", b"_INDEX_", b"_FIELD_"]

def zlib_streams(d):
    res = []
    for m in re.finditer(rb"\x78[\x01\x9c\xda]", d):
        off = m.start()
        try:
            o = zlib.decompressobj(15)
            out = o.decompress(d[off:]) + o.flush()
            if o.eof and len(out) > 8:
                res.append((off, out))
        except Exception:
            continue
    return res

def utf16_strings(b, minlen=2):
    out = []
    for m in re.finditer((rb"(?:[\x20-\x7e]\x00|[\x00-\xff][\x4e-\x9f]){%d,}" % minlen), b):
        try:
            s = m.group().decode("utf-16-le")
        except Exception:
            continue
        if len(s) >= minlen and all(ord(c) >= 32 for c in s):
            out.append((m.start(), s))
    return out

def doubles(b):
    out = []
    i = 0
    while i + 8 <= len(b):
        v = struct.unpack_from("<d", b, i)[0]
        if v == v and v not in (0.0,) and (1e-6 <= abs(v) <= 1e7) and len(repr(v)) <= 14:
            out.append((i, v))
        i += 1
    return out

for fn in ["GSPFiles_Bid.GSP", "GSPFiles_BidEditorGBQ.GSP", "GSPFiles_GBQ_4.GSP", "GSPFiles_FuncData.GSP", "GSPFiles_Config.GSP"]:
    fp = os.path.join(G, fn)
    if not os.path.exists(fp):
        continue
    d = open(fp, "rb").read()
    p("")
    p("=== %s  size=%d" % (fn, len(d)))
    # --- base64 段 ---
    m = max(re.finditer(rb"[A-Za-z0-9+/]{1000,}={0,2}", d), key=lambda x: len(x.group()), default=None)
    if m:
        b64 = m.group()
        try:
            raw = base64.b64decode(b64 + b"=" * ((-len(b64)) % 4))
        except Exception:
            raw = None
        if raw:
            p("  base64 段 [0x%x,0x%x) 长=%d → 解码 %d 字节, head=%s" % (
                m.start(), m.end(), len(b64), len(raw), raw[:24].hex(" ")))
            p("    解码体是否嵌套容器: magic14=%r" % raw[:14].decode("latin1"))
            zs = zlib_streams(raw)
            p("    解码体内 zlib 流 = %d" % len(zs))
            tu = utf16_strings(raw, 3)
            p("    解码体内 UTF-16 串 = %d, 例=%s" % (len(tu), [s for _, s in tu[:6]]))
    # --- zlib 流 ---
    zs = zlib_streams(d)
    p("  文件内 zlib 流 = %d, 解压合计 %d 字节" % (len(zs), sum(len(o) for _, o in zs)))
    allb = b"".join(o for _, o in zs)
    base = fn.replace(".GSP", "")
    if allb:
        with open(os.path.join(OUTD, base + ".bin"), "wb") as f:
            f.write(allb)
        tc = collections.Counter()
        for t in TAGS:
            # 标签在流里既有 ASCII 也有 UTF-16
            tc[t.decode()] = allb.count(t) + allb.count(t.decode().encode("utf-16-le"))
        p("  标签命中(ASCII+UTF16): %s" % dict(tc))
        tu = utf16_strings(allb, 2)
        p("  UTF-16 串 %d 个, 前 12: %s" % (len(tu), [s for _, s in tu[:12]]))
        dv = doubles(allb)
        p("  明文 double %d 个, 前 10: %s" % (len(dv), [(hex(o), v) for o, v in dv[:10]]))
        p("  解压体头 64B = %s" % allb[:64].hex(" "))
        # 结构：找 _DATA_STREAM_ 的位置
        pos = [mm.start() for mm in re.finditer(re.escape(b"_DATA_STREAM_"), allb)]
        pos2 = [mm.start() for mm in re.finditer(re.escape("_DATA_STREAM_".encode("utf-16-le")), allb)]
        p("  '_DATA_STREAM_' ASCII 位置 %d 个(前5 %s), UTF16 位置 %d 个(前5 %s)" % (
            len(pos), pos[:5], len(pos2), pos2[:5]))

open(os.path.join(OUT, "gbq7_struct.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten gbq7_struct.txt")
