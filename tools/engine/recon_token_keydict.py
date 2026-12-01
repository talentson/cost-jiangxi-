# -*- coding: utf-8 -*-
"""密钥字典攻击：用 Glodon 各 DLL 内可见字符串派生 DES/3DES 密钥，
对「编号 8 字节块」加密，与 token 原始 8 字节比对（只读）。

动机：
  - 房建编号恒为 8 位数字（00010104），恰好一个 DES 块，无需补齐；
  - token 跨册全局稳定 ⇒ 密钥为全局固定值，可能来自某常量字符串的派生；
  - prior 只试过默认键 c_DefDESKey，未做「字符串→密钥」的穷举派生。

筛法：先用首锚点单次加密候选，命中再用第二锚点确认，最后全量复验。
输出 _recon/token_keydict.txt
"""
from __future__ import annotations

import base64
import hashlib
import io
import os
import re
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

IDX = (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
       r"\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\人材机索引.Index")
BIN = r"D:\Program Files\Glodon\GCCP\6.0-X64\Bin"
OUT = r"D:\dsh\计价软件\_recon"
SOURCES = ["GLDCrypt.dll", "GSPEngine.dll", "GSP.dll", "GWPBase64.dll", "GLDCommon.dll"]


def parse_index(d: bytes):
    out, i, n = [], 0, len(d)
    while i + 2 < n:
        if i + 6 > n:
            break
        rid = struct.unpack_from("<i", d, i)[0]; i += 4
        lc = d[i]; i += 1
        code = d[i:i + lc]; i += lc
        ln = d[i]; i += 1
        _n = d[i:i + ln]; i += ln
        i += 4
        lt = d[i]; i += 1
        tok = d[i:i + lt]; i += lt
        try:
            raw = base64.b64decode(tok)
        except Exception:
            break
        if len(raw) != 8:
            continue
        out.append((rid & 0xFFFFFFFF, code.decode("ascii", "replace"), raw))
    return out


def enc(key: bytes, blk: bytes) -> bytes:
    c = Cipher(algorithms.TripleDES(key), modes.ECB())
    e = c.encryptor()
    return e.update(blk) + e.finalize()


def collect_strings() -> list[bytes]:
    seen = set()
    out = []
    for fn in SOURCES:
        p = os.path.join(BIN, fn)
        if not os.path.exists(p):
            continue
        b = open(p, "rb").read()
        for m in re.finditer(rb"[ -~]{4,64}", b):
            s = m.group()
            if s not in seen:
                seen.add(s)
                out.append(s)
    # 手工补充常见候选
    extra = [b"Glodon", b"glodon", b"GRANDSoft", b"grandsoft", b"GBQ", b"GCCP",
             b"JiangXi", b"jiangxi", b"jx2017", b"2017", b"12345678", b"GrandDog"]
    for s in extra:
        if s not in seen:
            out.append(s)
    return out


def key_variants(s: bytes):
    v = []
    for pad in (b"\0", b" "):
        v.append(("trunc8" + pad.decode("latin-1"), (s[:8]).ljust(8, pad)))
    v.append(("md5_8", hashlib.md5(s).digest()[:8]))
    v.append(("md5hex8", hashlib.md5(s).hexdigest().encode()[:8]))
    v.append(("sha1_8", hashlib.sha1(s).digest()[:8]))
    v.append(("sha256_8", hashlib.sha256(s).digest()[:8]))
    v.append(("md5_24", hashlib.md5(s).digest() + hashlib.md5(s + s).digest()[:8]))
    v.append(("md5_16", hashlib.md5(s).digest() + hashlib.md5(s[::-1]).digest()[:8]))
    return v


def plain_variants(rid: int, code: str):
    d = {}
    try:
        d["code8"] = code.encode()[:8].ljust(8, b"\0")
    except Exception:
        pass
    d["LE64"] = struct.pack("<q", rid)
    d["ascii_id8"] = str(rid).encode().ljust(8, b"\0")[:8]
    return d


def main() -> int:
    rows = parse_index(open(IDX, "rb").read())
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")

    strs = collect_strings()
    buf.write("候选字符串 %d 条，锚点 %d 条\n" % (len(strs), len(rows)))
    print("候选字符串 %d，锚点 %d" % (len(strs), len(rows)))

    r0, r1 = rows[0], rows[1]
    pv0 = plain_variants(r0[0], r0[1])
    pv1 = plain_variants(r1[0], r1[1])

    hits = []
    tested = 0
    for s in strs:
        for kn, k8 in key_variants(s):
            for key, klabel in ((k8, "DES"), (k8 * 3, "3DES")):
                for pn, blk in pv0.items():
                    tested += 1
                    try:
                        if enc(key, blk) != r0[2]:
                            continue
                    except Exception:
                        continue
                    # 第二锚点确认
                    if enc(key, pv1[pn]) != r1[2]:
                        continue
                    ok = 0
                    for rid, code, tok in rows:
                        pvs = plain_variants(rid, code)
                        if pn in pvs and enc(key, pvs[pn]) == tok:
                            ok += 1
                    hits.append((s.decode("latin-1", "replace")[:40], kn, klabel, pn, ok))
                    buf.write("<<< MATCH src=%r %s %s plain=%s 全量 %d/%d\n"
                              % (s[:40], kn, klabel, pn, ok, len(rows)))
                    print("MATCH", s[:40], kn, klabel, pn, ok)

    buf.write("\n测试组合 %d 次，命中 %d 个\n" % (tested, len(hits)))
    if not hits:
        buf.write("→ 字符串派生密钥字典攻击 0 命中（DES/3DES × 7 种派生 × 3 种明文）\n")

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "token_keydict.txt"), "w", encoding="utf-8").write(buf.getvalue())
    print("测试 %d 组，命中 %d" % (tested, len(hits)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
