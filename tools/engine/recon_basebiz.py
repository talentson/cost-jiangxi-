# -*- coding: utf-8 -*-
"""解剖 BaseBizModule64.dll（定额库 reader 候选）：导入表 + 密码学串 + 密钥常量（只读）。

关注：
  1) 是否导入 GWPBase64 / GLDCrypt 的 encrypt/decrypt —— 决定 token 解码是否外调；
  2) 是否内嵌 `c_DefDESKey` 字节 ce d2 ca c7 c1 f5 cf fe；
  3) 是否内嵌 GWP 那 16 字节固定常量；
  4) encrypt/decrypt/base64/token/key 相关 ASCII 串。
输出 _recon/basebiz.txt
"""
from __future__ import annotations

import io
import os
import re
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

TARGETS = [
    r"D:\Program Files\Glodon\GCCP\6.0-X64\Construction\16\Core\BaseBizModule64.dll",
    r"D:\Program Files\Glodon\GCCP\6.0-X64\Construction\16\Core\GBQBaseBizService64.dll",
    r"D:\Program Files\Glodon\GCCP\6.0-X64\Construction\16\Core\GBQDataSource64.dll",
]
OUT = r"D:\dsh\计价软件\_recon"

DEF_DES = bytes.fromhex("ced2cac7c1f5cffe")
GWP16 = bytes.fromhex("256c3f2ee9261df6f856099842662399")
GWP16_OLD = bytes.fromhex("256c3f2ee9261df68b56099842662399")

KW = re.compile(rb"(encrypt|decrypt|base64|Base64|token|Token|cipher|Cipher|DES|AES|"
                rb"secret|Secret|key|Key)")


def parse_imports(b: bytes):
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    nsec = struct.unpack_from("<H", b, pe + 6)[0]
    optsz = struct.unpack_from("<H", b, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", b, opt)[0]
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
                off = rp + (rva - va)
                return off if off < len(b) else None
        return None

    out = {}
    if not imp_rva:
        return out
    o = r2o(imp_rva)
    while o and o + 20 <= len(b):
        ilt, ts, fc, name_rva, iat = struct.unpack_from("<IIIII", b, o)
        if not name_rva:
            break
        no = r2o(name_rva)
        if no is None:
            break
        end = b.find(b"\0", no)
        dll = b[no:end].decode("latin-1", "replace")
        fns = []
        t = r2o(ilt or iat)
        if t:
            while t + 8 <= len(b):
                v = struct.unpack_from("<Q", b, t)[0]
                if v == 0:
                    break
                if not (v >> 63):
                    fo = r2o(v & 0x7FFFFFFF)
                    if fo:
                        e = b.find(b"\0", fo)
                        fns.append(b[fo + 2:e].decode("latin-1", "replace"))
                t += 8
        out[dll] = fns
        o += 20
    return out


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    for path in TARGETS:
        if not os.path.isfile(path):
            p("缺失 %s" % path)
            continue
        b = open(path, "rb").read()
        p("\n" + "=" * 78)
        p("文件 %s  (%d 字节)" % (os.path.basename(path), len(b)))
        p("=" * 78)

        imp = parse_imports(b)
        p("依赖 DLL 数 %d" % len(imp))
        interesting = {k: v for k, v in imp.items()
                       if re.search(r"GWP|GLDCrypt|GSP|GCRSA|GBQ|Base", k, re.I)}
        for dll, fns in sorted(interesting.items()):
            p("\n-- %s (%d 个函数)" % (dll, len(fns)))
            hit = [f for f in fns if re.search(r"encrypt|decrypt|crypt|DES|AES|MD5|Base64|Key",
                                                f, re.I)]
            for f in hit[:40]:
                p("     %s" % f)
            if not hit:
                p("     （无密码学相关导入）")

        p("\n-- 内嵌密钥常量检索")
        for nm, k in (("c_DefDESKey ce d2 ca c7 c1 f5 cf fe", DEF_DES),
                      ("GWP16 (f8)", GWP16),
                      ("GWP16 (8b, 旧记录)", GWP16_OLD)):
            idxs = []
            st = 0
            while True:
                i = b.find(k, st)
                if i < 0:
                    break
                idxs.append(i)
                st = i + 1
                if len(idxs) >= 6:
                    break
            p("   %-36s 命中 %d 次 %s" % (nm, len(idxs),
                                          " ".join(hex(x) for x in idxs) if idxs else ""))

        p("\n-- 密码学相关 ASCII 串（去重，最多 40）")
        strs = re.findall(rb"[\x20-\x7e]{6,120}", b)
        seen = set()
        cnt = 0
        for s in strs:
            if KW.search(s):
                t = s.decode("latin-1")
                if t in seen:
                    continue
                seen.add(t)
                p("   %s" % t)
                cnt += 1
                if cnt >= 40:
                    break

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "basebiz.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
