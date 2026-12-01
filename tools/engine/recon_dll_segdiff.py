# -*- coding: utf-8 -*-
"""DLL 加载后 .data/.rdata 段内存镜像 vs 磁盘镜像差分，抓运行时写入的密钥（只读）。

原理：initGlobalKeyValues 之类的静态初始化会把密钥写进模块全局区；
这些值磁盘上不存在（或为占位），加载后出现在内存里。
差分的每个变化区段都当作候选密钥材料，直接对锚点试 DES/3DES/AES。

只加载 DLL 并读内存，不调用任何业务函数、不改文件。
输出 _recon/dll_segdiff.txt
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
OUT = r"D:\dsh\计价软件\_recon"
IDX = (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
       r"\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\人材机索引.Index")
TARGETS = ["GWPBase64.dll", "GLDCrypt.dll", "GLDCommon.dll", "GSP.dll"]


def sections(b: bytes):
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    nsec = struct.unpack_from("<H", b, pe + 6)[0]
    optsz = struct.unpack_from("<H", b, pe + 20)[0]
    opt = pe + 24
    so = opt + optsz
    out = []
    for i in range(nsec):
        s = so + i * 40
        name = b[s:s + 8].rstrip(b"\0").decode("latin-1")
        vsize, vaddr, rawsz, rawptr = struct.unpack_from("<IIII", b, s + 8)
        out.append({"name": name, "rva": vaddr, "vsize": vsize,
                    "rawsz": rawsz, "rawptr": rawptr})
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


def des_enc(key: bytes, blk: bytes) -> bytes:
    c = Cipher(algorithms.TripleDES(key), modes.ECB())
    e = c.encryptor()
    return e.update(blk) + e.finalize()


def aes_enc(key: bytes, blk: bytes) -> bytes:
    c = Cipher(algorithms.AES(key), modes.ECB())
    e = c.encryptor()
    return e.update(blk) + e.finalize()


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    rows = parse_index()
    p("锚点 %d" % len(rows))
    r0, r1 = rows[0], rows[1]
    plains = {
        "code8": r0[1].encode()[:8].ljust(8, b"\0"),
        "LE64": struct.pack("<q", r0[0]),
    }
    plains1 = {
        "code8": r1[1].encode()[:8].ljust(8, b"\0"),
        "LE64": struct.pack("<q", r1[0]),
    }

    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(BIN)

    cands: list[tuple[str, bytes]] = []
    for tgt in TARGETS:
        path = os.path.join(BIN, tgt)
        if not os.path.exists(path):
            p("MISS %s" % tgt)
            continue
        disk = open(path, "rb").read()
        secs = sections(disk)
        try:
            h = ctypes.WinDLL(path)
        except OSError as e:
            p("LOAD FAIL %-16s %s" % (tgt, e))
            continue
        base = h._handle
        p("\n== %s base=0x%X ==" % (tgt, base))
        for s in secs:
            if s["name"] not in (".data", ".rdata", ".bss"):
                continue
            if s["rawsz"] == 0:
                continue
            try:
                mem = ctypes.string_at(base + s["rva"], s["rawsz"])
            except Exception as e:
                p("  读段失败 %s: %s" % (s["name"], e))
                continue
            f = disk[s["rawptr"]:s["rawptr"] + s["rawsz"]]
            diffs = [i for i in range(min(len(mem), len(f))) if mem[i] != f[i]]
            p("  %-7s rva=0x%06X size=%7d 差异字节 %d" % (s["name"], s["rva"], len(f), len(diffs)))
            if not diffs:
                continue
            # 把连续差异聚成区段
            segs = []
            st = prev = diffs[0]
            for d in diffs[1:]:
                if d == prev + 1:
                    prev = d
                    continue
                segs.append((st, prev))
                st = prev = d
            segs.append((st, prev))
            for a, b in segs[:20]:
                blob = mem[max(0, a - 8):min(len(mem), b + 9)]
                p("    差异段 0x%06X..0x%06X len=%d  mem=%s" % (a, b, b - a + 1, blob.hex(" ")))
                cands.append(("%s:%s@0x%X" % (tgt, s["name"], a), blob))

    p("\n== 用差异区段当密钥试解 ==")
    hit = 0
    for label, blob in cands:
        for klen, algo in ((8, "DES"), (16, "3DES16"), (24, "3DES24"),
                           (16, "AES16"), (24, "AES24"), (32, "AES32")):
            if len(blob) < klen:
                continue
            for off in range(0, min(len(blob) - klen + 1, 48)):
                key = blob[off:off + klen]
                if key.count(0) == klen or key.count(0xFF) == klen:
                    continue
                for pn, blk in plains.items():
                    try:
                        o = (aes_enc if algo.startswith("AES") else des_enc)(key, blk)
                    except Exception:
                        continue
                    if o != r0[2]:
                        continue
                    try:
                        o1 = (aes_enc if algo.startswith("AES") else des_enc)(key, plains1[pn])
                    except Exception:
                        continue
                    if o1 == r1[2]:
                        hit += 1
                        p("  <<< MATCH %s %s off=%d key=%s plain=%s" % (label, algo, off, key.hex(), pn))
    p("  命中 %d" % hit)
    if not hit:
        p("  → 模块加载后的段差异里没有能直接解 token 的密钥（或该 DLL 未触发初始化）")

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "dll_segdiff.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
