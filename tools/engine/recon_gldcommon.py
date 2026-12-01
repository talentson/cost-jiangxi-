# -*- coding: utf-8 -*-
"""侦察 GLDCommon.dll（prior 静态分析一直缺失的依赖）：导出符号 + 关键字符串（只读）。

GWPBase64.dll 依赖 GLDCommon.dll，且后者很可能含定额库读写/编解码核心。
输出 _recon/gldcommon.txt
"""
from __future__ import annotations

import os
import re
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

DLL = r"D:\Program Files\Glodon\GCCP\6.0-X64\Bin\GLDCommon.dll"
OUT = r"D:\dsh\计价软件\_recon"


def parse_exports(b: bytes):
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", b, opt)[0]
    exp_rva, _ = struct.unpack_from("<II", b, opt + (112 if magic == 0x20B else 96))
    if exp_rva == 0:
        return []
    nsec = struct.unpack_from("<H", b, pe + 6)[0]
    sec = opt + struct.unpack_from("<H", b, pe + 20)[0]
    sections = []
    for i in range(nsec):
        off = sec + i * 40
        va, vs, raw = struct.unpack_from("<III", b, off + 12)
        sections.append((va, vs, raw))

    def r2o(r):
        for va, vs, raw in sections:
            if va <= r < va + max(vs, 1):
                return raw + (r - va)
        return None

    eo = r2o(exp_rva)
    nnames = struct.unpack_from("<I", b, eo + 24)[0]
    no = r2o(struct.unpack_from("<I", b, eo + 32)[0])
    names = []
    for i in range(nnames):
        fo = r2o(struct.unpack_from("<I", b, no + i * 4)[0])
        if fo is None:
            continue
        end = b.index(b"\0", fo)
        names.append(b[fo:end].decode("latin-1"))
    return names


def main() -> int:
    b = open(DLL, "rb").read()
    lines = ["size=%d" % len(b)]

    exports = parse_exports(b)
    lines.append("\n== 导出 %d ==" % len(exports))
    for n in exports:
        lines.append("  " + n)

    strs = re.findall(rb"[ -~]{4,}", b)
    kw = re.compile(rb"(?i)(token|crypt|encrypt|decrypt|des|aes|key|base64|encode|decode|"
                    rb"index|\.dat|\.Index|salt|hash|zlib|compress|uncompress)")
    seen = set()
    lines.append("\n== 关键字符串 ==")
    for s in strs:
        if kw.search(s) and s not in seen:
            seen.add(s)
            lines.append("  " + s.decode("latin-1"))

    os.makedirs(OUT, exist_ok=True)
    txt = "\n".join(lines)
    open(os.path.join(OUT, "gldcommon.txt"), "w", encoding="utf-8").write(txt)
    print("导出 %d, 关键串 %d" % (len(exports), len(seen)))
    print(txt[:3500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
