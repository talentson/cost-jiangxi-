# -*- coding: utf-8 -*-
"""反汇编 GNDBEngine64 中 DES 调用点前的一段，还原密钥拼装（只读）。

已定位：
  0x180080AD7  call DES(in=字符串, len=strlen, key=[rsp+0x40])
  0x180080DA3  call DES(...)   —— 前置指令在逐字节拼 [rsp+0x58..0x5f]
  0x1800B245A  call DESEncrypt(...)
输出 _recon/des_range.txt
"""
from __future__ import annotations

import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

from capstone import Cs, CS_ARCH_X86, CS_MODE_64

PATH = r"D:\Program Files\Glodon\GCCP\6.0-X64\Construction\16\Core\GNDBEngine64.dll"
OUT = r"D:\dsh\计价软件\_recon"

RANGES = [
    ("A 字符串DES key@[rsp+0x40]", 0x1800809C0, 0x180080AE5),
    ("B 逐字节拼key key@[rsp+0x58]", 0x180080C40, 0x180080DB0),
    ("C DESEncrypt 0x1800B245A", 0x1800B23E0, 0x1800B2470),
    ("D DESEncrypt 0x1800B2538", 0x1800B24C0, 0x1800B2550),
]

b = open(PATH, "rb").read()
pe = struct.unpack_from("<I", b, 0x3C)[0]
nsec = struct.unpack_from("<H", b, pe + 6)[0]
optsz = struct.unpack_from("<H", b, pe + 20)[0]
opt = pe + 24
magic = struct.unpack_from("<H", b, opt)[0]
IMAGEBASE = struct.unpack_from("<Q", b, opt + 24)[0] if magic == 0x20B \
    else struct.unpack_from("<I", b, opt + 28)[0]
so = opt + optsz
SECS = []
for i in range(nsec):
    s = so + i * 40
    vsize, vaddr, rawsz, rawptr = struct.unpack_from("<IIII", b, s + 8)
    chars = struct.unpack_from("<I", b, s + 36)[0]
    SECS.append(dict(va=vaddr, vs=vsize, rp=rawptr, rs=rawsz, ch=chars))


def va2off(va):
    rva = va - IMAGEBASE
    for s in SECS:
        if s["va"] <= rva < s["va"] + max(s["vs"], s["rs"]):
            o = s["rp"] + (rva - s["va"])
            return o if 0 <= o < len(b) else None
    return None


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    md = Cs(CS_ARCH_X86, CS_MODE_64)
    md.detail = True
    md.skipdata = True
    for name, va0, va1 in RANGES:
        p("\n" + "=" * 76)
        p("%s   0x%X .. 0x%X" % (name, va0, va1))
        p("=" * 76)
        o = va2off(va0)
        if o is None:
            p("  区间无法换算")
            continue
        data = b[o: o + (va1 - va0)]
        for ins in md.disasm(data, va0):
            if ins.id == 0:
                continue
            try:
                txt = ins.mnemonic + " " + ins.op_str
            except Exception:
                txt = ins.mnemonic
            p("  %016X  %-24s %s" % (ins.address, ins.bytes.hex(" "), txt))

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "des_range.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
