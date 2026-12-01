# -*- coding: utf-8 -*-
"""用 initGlobalKeyValues 写出的运行时密钥，对锚点做全组合试解（只读）。

密钥来源：GWPBase64.dll 调用 initGlobalKeyValues 后 .data+0xC970 出现
  25 6c 3f 2e e9 26 1d f6 8b 56 09 98 42 66 23 99
本脚本：
  1) 该地址周边 0x180 字节结构 dump；
  2) 该 16 字节及其子窗口 × DES/3DES/AES × ECB/CBC × 5 种明文 × 加/解密；
  3) 首锚点筛，第二锚点确认，命中则全量复验。
输出 _recon/gwp_key_test.txt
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
OFF = 0x00C970  # .data 段内偏移（段 RVA 由 PE 解析得出）


def data_rva(path: str) -> tuple[int, int]:
    b = open(path, "rb").read()
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    nsec = struct.unpack_from("<H", b, pe + 6)[0]
    optsz = struct.unpack_from("<H", b, pe + 20)[0]
    so = pe + 24 + optsz
    for i in range(nsec):
        s = so + i * 40
        name = b[s:s + 8].rstrip(b"\0").decode("latin-1")
        vsize, vaddr, rawsz, rawptr = struct.unpack_from("<IIII", b, s + 8)
        if name == ".data":
            return vaddr, vsize
    raise RuntimeError(".data not found")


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
        name = d[i:i + ln]; i += ln
        i += 4
        lt = d[i]; i += 1
        tok = d[i:i + lt]; i += lt
        try:
            raw = base64.b64decode(tok)
            nm = name.decode("gbk")
        except Exception:
            break
        if len(raw) == 8:
            rows.append((rid & 0xFFFFFFFF, code.decode("ascii", "replace"), nm, raw))
    return rows


def crypt(algo: str, key: bytes, blk: bytes, enc: bool, cbc: bool) -> bytes:
    if algo == "AES":
        alg = algorithms.AES(key)
        m = modes.CBC(b"\0" * 16) if cbc else modes.ECB()
    else:
        alg = algorithms.TripleDES(key)
        m = modes.CBC(b"\0" * 8) if cbc else modes.ECB()
    c = Cipher(alg, m)
    f = c.encryptor() if enc else c.decryptor()
    return f.update(blk) + f.finalize()


def plains(rid, code, name):
    b = {}
    try:
        b["code8"] = code.encode()[:8].ljust(8, b"\0")
        b["code8_r"] = code.encode()[-8:].rjust(8, b"\0")
    except Exception:
        pass
    b["LE64"] = struct.pack("<q", rid)
    b["BE64"] = struct.pack(">q", rid)
    b["ascii_id"] = str(rid).encode().ljust(8, b"\0")[:8]
    try:
        b["name8"] = name.encode("gbk")[:8].ljust(8, b"\0")
    except Exception:
        pass
    return b


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    # 1) 取运行时密钥并 dump 周边
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(BIN)
    h = ctypes.WinDLL(DLL)
    base = h._handle
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetProcAddress.restype = ctypes.c_void_p
    k32.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    a = k32.GetProcAddress(ctypes.c_void_p(base), b"?initGlobalKeyValues@GBQEncryptUtils@@SAXXZ")
    ctypes.WINFUNCTYPE(None)(a)()
    drva, dsize = data_rva(DLL)
    p("== .data RVA=0x%X size=%d，取偏移 0x%X 周边 0x180 字节（调用 initGlobalKeyValues 之后）=="
      % (drva, dsize, OFF - 0x60))
    region = ctypes.string_at(base + drva + OFF - 0x60, 0x180)
    for i in range(0, len(region), 16):
        p("  %+05X  %-47s %s" % (i - 0x60, region[i:i + 16].hex(" "),
                                 "".join(chr(c) if 32 <= c < 127 else "." for c in region[i:i + 16])))

    # 密钥候选：以 0xC970 为锚，试 0/8/16/24 偏移的 8/16/24/32 字节窗口
    keyblobs = {}
    for back in (0, 4, 8, 12, 16):
        start = 0x60 - back
        for klen in (8, 16, 24, 32):
            if start < 0 or start + klen > len(region):
                continue
            kb = region[start:start + klen]
            if kb.count(0) == klen:
                continue
            keyblobs["back%d_len%d" % (back, klen)] = kb

    p("\n候选密钥 %d 个" % len(keyblobs))
    for k, v in keyblobs.items():
        p("  %-14s %s" % (k, v.hex(" ")))

    rows = parse_index()
    r0, r1 = rows[0], rows[1]
    p0 = plains(r0[0], r0[1], r0[2])
    p1 = plains(r1[0], r1[1], r1[2])

    hits = []
    combos = 0
    for kn, kb in keyblobs.items():
        for algo, klen in (("DES", 8), ("3DES", 16), ("3DES", 24), ("AES", 16), ("AES", 24), ("AES", 32)):
            if len(kb) < klen:
                continue
            key = kb[:klen]
            for cbc in (False, True):
                for pn, blk in p0.items():
                    for enc in (True, False):
                        combos += 1
                        try:
                            o = crypt(algo, key, blk, enc, cbc)
                        except Exception:
                            continue
                        if o[:8] != r0[3]:
                            continue
                        try:
                            o1 = crypt(algo, key, p1[pn], enc, cbc)
                        except Exception:
                            continue
                        if o1[:8] != r1[3]:
                            continue
                        ok = 0
                        for rid, code, nm, tok in rows:
                            pv = plains(rid, code, nm)
                            if pn in pv and crypt(algo, key, pv[pn], enc, cbc)[:8] == tok:
                                ok += 1
                        hits.append((kn, algo, klen, cbc, pn, "ENC" if enc else "DEC", ok))
                        p("  <<< MATCH %s %s-%d cbc=%s %s %s 全量 %d/%d"
                          % (kn, algo, klen, cbc, pn, "ENC" if enc else "DEC", ok, len(rows)))

    p("\n组合 %d 次，命中 %d" % (combos, len(hits)))
    if not hits:
        p("→ 该运行时密钥不用于 token（或明文/算法不在此组合内）")

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "gwp_key_test.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
