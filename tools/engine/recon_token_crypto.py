# -*- coding: utf-8 -*-
"""2017 token 密码学假设枚举（只读，纯 Python；不命中即如实记录）。

锚点来自 _recon/token_index_anchors.tsv：code(ASCII) / name(GBK) / flag / id / token raw 8B。
枚举：3DES-ECB/CBC、常见摘要截断、CRC32 组合、XOR；明文块候选覆盖编号/序号/标志/名称。
输出 _recon/token_crypto.txt
"""
from __future__ import annotations

import base64
import hashlib
import io
import os
import struct
import sys
import zlib

sys.stdout.reconfigure(encoding="utf-8")

OUT = r"D:\dsh\计价软件\_recon"
TSV = os.path.join(OUT, "token_index_anchors.tsv")

KEY_GBK = bytes.fromhex("ce d2 ca c7 c1 f5 cf fe")  # DLL c_DefDESKey 实测字节


def load():
    rows = []
    with open(TSV, encoding="utf-8") as f:
        next(f)
        for line in f:
            code, name, flag, tok, raw = line.rstrip("\n").split("\t")
            rows.append({"code": code, "name": name, "flag": int(flag),
                         "tok": tok, "raw": bytes.fromhex(raw)})
    return rows


def blocks_for(r: dict) -> dict[str, bytes]:
    cb = r["code"].encode("ascii")
    nb = r["name"].encode("gbk", errors="replace")
    out = {}
    out["code_rpad0"] = cb.ljust(8, b"\0")[:8]
    out["code_rpadsp"] = cb.ljust(8, b" ")[:8]
    out["code_lpad0"] = cb.rjust(8, b"\0")[:8]
    out["code_first8"] = cb[:8]
    out["id_flag"] = struct.pack("<ii", 0, r["flag"])  # id 列在 tsv 未带，先用 flag
    out["flag0"] = struct.pack("<ii", r["flag"], 0)
    out["name_first8"] = nb[:8].ljust(8, b"\0")
    # 编号数值化
    if r["code"].isdigit():
        n = int(r["code"])
        out["codenum_i64"] = struct.pack("<q", n)
        out["codenum_hi0"] = struct.pack("<ii", n, 0)
    return out


def main() -> int:
    rows = load()
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n"); print(s)

    p("锚点:", len(rows), " 默认密钥 GBK:", KEY_GBK.hex(" "))

    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    keys = {
        "def8": KEY_GBK,
        "def16": (KEY_GBK * 2)[:16],
        "def24": (KEY_GBK * 3)[:24],
        "zero8": b"\0" * 8,
    }

    def tdes_enc(key, block, mode_name):
        try:
            alg = algorithms.TripleDES(key)
            mode = modes.ECB() if mode_name == "ECB" else modes.CBC(b"\0" * 8)
            c = Cipher(alg, mode)
            e = c.encryptor()
            return (e.update(block) + e.finalize())[:8]
        except Exception:
            return None

    # 1) 3DES 枚举
    p("\n== 3DES 加密命中统计（明文块 × 密钥 × 模式）==")
    hits = []
    for r in rows[:400]:
        for bn, blk in blocks_for(r).items():
            if len(blk) != 8:
                continue
            for kn, kv in keys.items():
                if len(kv) not in (16, 24):
                    continue
                for mn in ("ECB", "CBC"):
                    o = tdes_enc(kv, blk, mn)
                    if o == r["raw"]:
                        hits.append((r["code"], bn, kn, mn))
    p("  3DES 命中:", len(hits), hits[:5])

    # 2) 摘要截断
    p("\n== 摘要截断命中统计 ==")
    hash_hits = []
    for r in rows[:400]:
        cands = {
            "md5(code)[:8]": hashlib.md5(r["code"].encode()).digest()[:8],
            "md5(name)[:8]": hashlib.md5(r["name"].encode("gbk")).digest()[:8],
            "sha1(code)[:8]": hashlib.sha1(r["code"].encode()).digest()[:8],
            "sha256(code)[:8]": hashlib.sha256(r["code"].encode()).digest()[:8],
            "md5(code+key)[:8]": hashlib.md5(r["code"].encode() + KEY_GBK).digest()[:8],
        }
        for hn, hv in cands.items():
            if hv == r["raw"]:
                hash_hits.append((r["code"], hn))
    p("  摘要命中:", len(hash_hits), hash_hits[:5])

    # 3) CRC32 组合
    p("\n== CRC32 组合命中统计 ==")
    crc_hits = []
    for r in rows[:400]:
        cr = zlib.crc32(r["code"].encode()) & 0xFFFFFFFF
        cands = {
            "crc32(code) i64": struct.pack("<q", cr),
            "crc32(code) hi0": struct.pack("<II", cr, 0),
            "crc32(code) 0hi": struct.pack("<II", 0, cr),
        }
        for hn, hv in cands.items():
            if hv == r["raw"]:
                crc_hits.append((r["code"], hn))
    p("  CRC 命中:", len(crc_hits), crc_hits[:5])

    # 4) XOR 重复密钥
    p("\n== XOR 命中统计 ==")
    xor_hits = []
    for r in rows[:400]:
        for bn, blk in blocks_for(r).items():
            if len(blk) != 8:
                continue
            o = bytes(a ^ b for a, b in zip(blk, KEY_GBK))
            if o == r["raw"]:
                xor_hits.append((r["code"], bn))
    p("  XOR 命中:", len(xor_hits), xor_hits[:5])

    # 5) 样例人工对照：第一条各候选与 token raw
    r0 = rows[0]
    p("\n== 首锚点对照: code=%s name=%s tok=%s raw=%s ==" % (
        r0["code"], r0["name"], r0["tok"], r0["raw"].hex(" ")))
    for bn, blk in blocks_for(r0).items():
        p("  明文 %-12s = %s" % (bn, blk.hex(" ")))
    for kn, kv in keys.items():
        if len(kv) in (16, 24):
            for mn in ("ECB", "CBC"):
                o = tdes_enc(kv, blocks_for(r0)["code_rpad0"], mn)
                p("  3DES %s %s(code_rpad0) = %s" % (kn, mn, o.hex(" ") if o else "-"))

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "token_crypto.txt"), "w", encoding="utf-8").write(buf.getvalue())
    p("\nwritten:", os.path.join(OUT, "token_crypto.txt"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
