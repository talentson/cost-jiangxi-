# -*- coding: utf-8 -*-
"""dump GNDBEngine64 对 GLDCrypt/GLDZip 的导入项原始值（只读诊断）。"""
from __future__ import annotations

import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

PATH = r"D:\Program Files\Glodon\GCCP\6.0-X64\Construction\16\Core\GNDBEngine64.dll"
b = open(PATH, "rb").read()

pe = struct.unpack_from("<I", b, 0x3C)[0]
nsec = struct.unpack_from("<H", b, pe + 6)[0]
optsz = struct.unpack_from("<H", b, pe + 20)[0]
opt = pe + 24
magic = struct.unpack_from("<H", b, opt)[0]
imagebase = struct.unpack_from("<Q", b, opt + 24)[0]
ddoff = opt + (112 if magic == 0x20B else 96)
imp_rva = struct.unpack_from("<I", b, ddoff + 8)[0]

secs = []
so = opt + optsz
for i in range(nsec):
    s = so + i * 40
    nm = b[s:s + 8].rstrip(b"\0").decode("latin-1")
    vsize, vaddr, rawsz, rawptr = struct.unpack_from("<IIII", b, s + 8)
    secs.append((nm, vaddr, vsize, rawptr, rawsz))


def r2o(rva):
    for nm, va, vs, rp, rs in secs:
        if va <= rva < va + max(vs, rs):
            o = rp + (rva - va)
            return o if 0 <= o < len(b) else None
    return None


print("ImageBase 0x%X  ImportDir RVA 0x%X" % (imagebase, imp_rva))
o = r2o(imp_rva)
while o and o + 20 <= len(b):
    ilt, ts, fc, nrva, iat = struct.unpack_from("<IIIII", b, o)
    if not nrva:
        break
    no = r2o(nrva)
    dll = b[no:b.find(b"\0", no)].decode("latin-1") if no else "?"
    if dll in ("GLDCrypt.dll", "GLDZip.dll", "CRYPT32.dll"):
        print("\n=== %s  ILT RVA=0x%X  IAT RVA=0x%X ===" % (dll, ilt, iat))
        t = r2o(ilt or iat)
        k = 0
        while t and t + 8 <= len(b):
            v = struct.unpack_from("<Q", b, t)[0]
            if v == 0:
                break
            kind = "ORDINAL" if (v >> 63) else "NAME"
            extra = ""
            if kind == "ORDINAL":
                extra = " ord=%d" % (v & 0xFFFF)
            else:
                fo = r2o(v & 0x7FFFFFFF)
                if fo is None:
                    extra = " <name RVA 无法换算: 0x%X>" % (v & 0x7FFFFFFF)
                else:
                    hint = struct.unpack_from("<H", b, fo)[0]
                    e = b.find(b"\0", fo + 2)
                    extra = " hint=%d name=%r" % (hint, b[fo + 2:e].decode("latin-1", "replace"))
            print("   [%d] raw=0x%016X %s%s" % (k, v, kind, extra))
            t += 8
            k += 1
    o += 20
