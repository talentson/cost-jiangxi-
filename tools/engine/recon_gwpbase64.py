# -*- coding: utf-8 -*-
"""侦察 GWPBase64.dll：导出符号 + 密码学关键字符串（只读）。

prior 直调只覆盖 GLDCrypt.dll；本 DLL 是 CryptoPP 包装层，
含 GBQEncryptUtils::encryptParam/decryptParam 与流加解密，是下一轮对照对象。
输出 _recon/gwpbase64.txt
"""
from __future__ import annotations

import os
import re
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

DLL = r"D:\Program Files\Glodon\GCCP\6.0-X64\Bin\GWPBase64.dll"
OUT = r"D:\dsh\计价软件\_recon"


def parse_exports(b: bytes):
    e = struct.unpack_from("<I", b, 0x3C)[0]
    coff = e + 4
    nsec = struct.unpack_from("<H", b, coff + 2)[0]
    optsz = struct.unpack_from("<H", b, coff + 16)[0]
    opt = coff + 20
    magic = struct.unpack_from("<H", b, opt)[0]
    # PE32+ export dir is data dir[0], offset opt+112 (PE32+) / opt+96 (PE32)
    dd = opt + (112 if magic == 0x20B else 96)
    exp_rva, exp_size = struct.unpack_from("<II", b, dd)
    so = opt + optsz
    secs = []
    for i in range(nsec):
        s = so + i * 40
        vaddr, vsize, rawptr = struct.unpack_from("<III", b, s + 12)
        secs.append((vaddr, vsize, rawptr))

    def rva2off(rva):
        for vaddr, vsize, rawptr in secs:
            if vaddr <= rva < vaddr + max(vsize, 1):
                return rawptr + (rva - vaddr)
        return None

    if exp_rva == 0:
        return []
    eo = rva2off(exp_rva)
    n_names = struct.unpack_from("<I", b, eo + 24)[0]
    names_rva = struct.unpack_from("<I", b, eo + 32)[0]
    no = rva2off(names_rva)
    names = []
    for i in range(n_names):
        nrva = struct.unpack_from("<I", b, no + i * 4)[0]
        o = rva2off(nrva)
        if o is None:
            continue
        end = b.index(b"\0", o)
        names.append(b[o:end].decode("latin-1"))
    return names


def main() -> int:
    b = open(DLL, "rb").read()
    lines = ["size=%d" % len(b)]
    exports = parse_exports(b)
    lines.append("\n== 导出符号 %d ==" % len(exports))
    for n in exports:
        lines.append("  " + n)

    strs = re.findall(rb"[ -~]{5,}", b)
    kw = re.compile(rb"(?i)(encrypt|decrypt|des|aes|rc4|tea|key|base64|hash|md5|sha|crc|token|salt|crypt|param|stream)")
    seen = set()
    lines.append("\n== 密码学关键字符串（去重）==")
    for s in strs:
        if kw.search(s) and s not in seen:
            seen.add(s)
            lines.append("  " + s.decode("latin-1"))

    os.makedirs(OUT, exist_ok=True)
    txt = "\n".join(lines)
    open(os.path.join(OUT, "gwpbase64.txt"), "w", encoding="utf-8").write(txt)
    print(txt[:6000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
