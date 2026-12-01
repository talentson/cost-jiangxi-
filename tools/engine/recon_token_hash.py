# -*- coding: utf-8 -*-
"""64 位非加密哈希字典攻击：锚点 code/name -> token raw 8B（只读）。

候选哈希：CRC64 ECMA/ISO、FNV-1a 64、Murmur64A/B、xxHash64；种子 0/固定常量；
摘要按 LE/BE 取 8 字节；明文变体覆盖编号 ASCII / 名称 GBK / 拼接。
输出 _recon/token_hash.txt
"""
from __future__ import annotations

import os
import struct
import sys
import zlib

sys.stdout.reconfigure(encoding="utf-8")

OUT = r"D:\dsh\计价软件\_recon"
TSV = os.path.join(OUT, "token_index_anchors.tsv")
MASK = 0xFFFFFFFFFFFFFFFF


# ---------- 哈希实现 ----------
def crc64(data: bytes, poly: int, init: int, refin: bool, xorout: int) -> int:
    crc = init
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc >> 1) ^ (poly if crc & 1 else 0)) & MASK
    return crc ^ xorout


def fnv1a64(data: bytes) -> int:
    h = 0xcbf29ce484222325
    for b in data:
        h ^= b
        h = (h * 0x100000001b3) & MASK
    return h


def murmur64a(data: bytes, seed: int = 0) -> int:
    m = 0xc6a4a7935bd1e995
    r = 47
    h = (seed ^ (len(data) * m)) & MASK
    n = len(data) // 8
    for i in range(n):
        k = struct.unpack_from("<Q", data, i * 8)[0]
        k = (k * m) & MASK
        k ^= k >> r
        k = (k * m) & MASK
        h ^= k
        h = (h * m) & MASK
    tail = data[n * 8:]
    k = 0
    for j, b in enumerate(tail):
        k |= b << (8 * j)
    if tail:
        k = (k * m) & MASK
        k ^= k >> r
        k = (k * m) & MASK
        h ^= k
    h ^= h >> r
    h = (h * m) & MASK
    h ^= h >> r
    return h


def xxh64(data: bytes, seed: int = 0) -> int:
    p1, p2, p3, p4, p5 = 0x9E3779B185EBCA87, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9, 0x85EBCA77C2B2AE63, 0x27D4EB2F165667C5

    def rot(x, r):
        return ((x << r) | (x >> (64 - r))) & MASK

    def round_(a, k):
        a = (a + (k * p2) & MASK) & MASK
        a = rot(a, 31)
        return (a * p1) & MASK

    n = len(data)
    if n >= 32:
        v1 = (seed + p1 + p2) & MASK
        v2 = (seed + p2) & MASK
        v3 = seed & MASK
        v4 = (seed - p1) & MASK
        i = 0
        while i + 32 <= n:
            v1 = round_(v1, struct.unpack_from("<Q", data, i)[0])
            v2 = round_(v2, struct.unpack_from("<Q", data, i + 8)[0])
            v3 = round_(v3, struct.unpack_from("<Q", data, i + 16)[0])
            v4 = round_(v4, struct.unpack_from("<Q", data, i + 24)[0])
            i += 32
        h = (rot(v1, 1) + rot(v2, 7) + rot(v3, 12) + rot(v4, 18)) & MASK
        for v in (v1, v2, v3, v4):
            h ^= round_(0, v)
            h = (h * p1 + p4) & MASK
    else:
        h = (seed + p5) & MASK
    i = 0
    while i + 8 <= n:
        k = struct.unpack_from("<Q", data, i)[0]
        k = round_(0, k)
        h ^= k
        h = (rot(h, 27) * p1 + p4) & MASK
        i += 8
    if i + 4 <= n:
        h ^= struct.unpack_from("<I", data, i)[0] * p1
        h = (rot(h, 23) * p2 + p3) & MASK
        i += 4
    while i < n:
        h ^= data[i] * p5
        h = (rot(h, 11) * p1) & MASK
        i += 1
    h ^= h >> 33
    h = (h * p2) & MASK
    h ^= h >> 29
    h = (h * p3) & MASK
    h ^= h >> 32
    return h


HASHES = {
    "crc64_ecma": lambda b: crc64(b, 0x42F0E1EBA9EA3693, MASK, True, MASK),
    "crc64_iso": lambda b: crc64(b, 0xD800000000000000, MASK, True, MASK),
    "fnv1a64": fnv1a64,
    "murmur64a": murmur64a,
    "xxh64": xxh64,
}


def main() -> int:
    rows = []
    with open(TSV, encoding="utf-8") as f:
        next(f)
        for line in f:
            code, name, flag, tok, raw = line.rstrip("\n").split("\t")
            rows.append((code, name, bytes.fromhex(raw)))
    print("锚点:", len(rows))

    variants = {}
    for code, name, _ in rows[:1]:
        pass

    def plaintexts(code: str, name: str):
        cb, nb = code.encode(), name.encode("gbk", errors="replace")
        return {
            "code": cb,
            "code_pad0": cb.ljust(8, b"\0")[:8],
            "name": nb,
            "code+name": cb + nb,
            "name+code": nb + cb,
        }

    hits = []
    for hn, hf in HASHES.items():
        for vn in ("code", "code_pad0", "name", "code+name", "name+code"):
            for endian in ("<Q", ">Q"):
                ok = 0
                sample = None
                for code, name, raw in rows:
                    pt = plaintexts(code, name)[vn]
                    dig = struct.pack(endian, hf(pt))
                    if dig == raw:
                        ok += 1
                        sample = (code, name)
                if ok:
                    hits.append((hn, vn, endian, ok, sample))
                print("  %-12s %-10s %s 命中 %d" % (hn, vn, endian, ok))

    print("\n== 命中汇总 ==")
    for h in hits:
        print("  ", h)
    if not hits:
        print("  全部 0 命中")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
