# -*- coding: utf-8 -*-
"""显式调用 GWPBase64 的全局密钥初始化，取调用前后内存差分，抓运行时密钥（只读）。

流程：加载 DLL → 快照 .rdata/.data → 调 initGlobalKeyValues/initGlobalQ4KeyValues
     → 再快照 → 差分 → 差异区段当候选密钥试解 token 锚点。
不写文件、不碰数据库；若 DLL 初始化依赖 Qt 应用实例，调用可能抛错，脚本会记录而不掩盖。
输出 _recon/gwp_init.txt
"""
from __future__ import annotations

import base64
import ctypes
import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

BIN = r"D:\Program Files\Glodon\GCCP\6.0-X64\Bin"
DLL = os.path.join(BIN, "GWPBase64.dll")
OUT = r"D:\dsh\计价软件\_recon"
IDX = (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
       r"\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\人材机索引.Index")

SYMS = {
    "initGlobalKeyValues": "?initGlobalKeyValues@GBQEncryptUtils@@SAXXZ",
    "initGlobalQ4KeyValues": "?initGlobalQ4KeyValues@GBQEncryptUtils@@SAXXZ",
}


def sections(b: bytes):
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    nsec = struct.unpack_from("<H", b, pe + 6)[0]
    optsz = struct.unpack_from("<H", b, pe + 20)[0]
    so = pe + 24 + optsz
    out = []
    for i in range(nsec):
        s = so + i * 40
        name = b[s:s + 8].rstrip(b"\0").decode("latin-1")
        vsize, vaddr, rawsz, rawptr = struct.unpack_from("<IIII", b, s + 8)
        out.append((name, vaddr, vsize, rawsz, rawptr))
    return out


def parse_index():
    d = open(IDX, "rb").read()
    rows, i, n = [], 0, len(d)
    while i + 2 < n:
        if i + 6 > n:
            break
        rid = struct.unpack_from("<i", d, i)[0]; i += 4
        lc = d[i]; i += 1
        code = d[i:i + lc]; i += lc
        ln = d[i]; i += 1
        i += ln
        i += 4
        lt = d[i]; i += 1
        tok = d[i:i + lt]; i += lt
        try:
            raw = base64.b64decode(tok)
        except Exception:
            break
        if len(raw) == 8:
            rows.append((rid & 0xFFFFFFFF, code.decode("ascii", "replace"), raw))
    return rows


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    rows = parse_index()
    r0, r1 = rows[0], rows[1]
    p0 = {"code8": r0[1].encode()[:8].ljust(8, b"\0"), "LE64": struct.pack("<q", r0[0])}
    p1 = {"code8": r1[1].encode()[:8].ljust(8, b"\0"), "LE64": struct.pack("<q", r1[0])}

    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(BIN)
    disk = open(DLL, "rb").read()
    secs = sections(disk)

    try:
        h = ctypes.WinDLL(DLL)
    except OSError as e:
        p("LOAD FAIL %s" % e)
        open(os.path.join(OUT, "gwp_init.txt"), "w", encoding="utf-8").write(buf.getvalue())
        return 1
    base = h._handle
    p("loaded base=0x%X" % base)

    targets = [(n, rva, vsize) for n, rva, vsize, rawsz, rawptr in secs
               if n in (".data", ".rdata", ".bss") and vsize > 0]

    def snap():
        out = {}
        for n, rva, vsize in targets:
            try:
                out[n] = (rva, ctypes.string_at(base + rva, min(vsize, 4 << 20)))
            except Exception as e:
                p("  snapshot fail %s: %s" % (n, e))
        return out

    before = snap()
    p("快照段: %s" % ", ".join("%s=%d" % (k, len(v[1])) for k, v in before.items()))

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetProcAddress.restype = ctypes.c_void_p
    k32.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]

    for name, sym in SYMS.items():
        a = k32.GetProcAddress(ctypes.c_void_p(base), sym.encode())
        p("\n%s @ %s" % (name, hex(a) if a else "NOT FOUND"))
        if not a:
            continue
        try:
            f = ctypes.WINFUNCTYPE(None)(a)
            f()
            p("  调用返回正常")
        except Exception as e:
            p("  调用异常: %s" % e)

    after = snap()

    cands = []
    p("\n== 调用前后差分 ==")
    for n in before:
        rva, b = before[n]
        if n not in after:
            continue
        _, a2 = after[n]
        if len(a2) != len(b):
            p("  %-7s 长度变化 %d -> %d" % (n, len(b), len(a2)))
            continue
        diffs = [i for i in range(len(b)) if b[i] != a2[i]]
        if not diffs:
            p("  %-7s 无变化" % n)
            continue
        segs, st, prev = [], diffs[0], diffs[0]
        for d in diffs[1:]:
            if d == prev + 1:
                prev = d
                continue
            segs.append((st, prev))
            st = prev = d
        segs.append((st, prev))
        p("  %-7s 变化字节 %d，区段 %d 个" % (n, len(diffs), len(segs)))
        for s0, s1 in segs[:40]:
            lo = max(0, s0 - 8)
            hi = min(len(a2), s1 + 9)
            blob = a2[lo:hi]
            p("    0x%06X..0x%06X  %s" % (s0, s1, blob.hex(" ")))
            cands.append((n, s0, blob))

    p("\n== 用变化区段试解 token ==")
    hit = 0
    for n, off, blob in cands:
        for klen, algo in ((8, "DES"), (16, "3DES"), (24, "3DES"), (16, "AES"), (24, "AES"), (32, "AES")):
            for k0 in range(0, max(1, len(blob) - klen + 1)):
                key = blob[k0:k0 + klen]
                if len(key) < klen:
                    continue
                for pn, blk in p0.items():
                    try:
                        alg = algorithms.AES(key) if algo == "AES" else algorithms.TripleDES(key)
                        c = Cipher(alg, modes.ECB())
                        e = c.encryptor()
                        o = e.update(blk) + e.finalize()
                    except Exception:
                        continue
                    if o[:8] != r0[2]:
                        continue
                    try:
                        alg = algorithms.AES(key) if algo == "AES" else algorithms.TripleDES(key)
                        c = Cipher(alg, modes.ECB())
                        e = c.encryptor()
                        o1 = e.update(p1[pn]) + e.finalize()
                    except Exception:
                        continue
                    if o1[:8] == r1[2]:
                        hit += 1
                        p("  <<< MATCH %s@0x%X %s off=%d key=%s plain=%s"
                          % (n, off, algo, k0, key.hex(), pn))
    p("  命中 %d" % hit)

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "gwp_init.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
