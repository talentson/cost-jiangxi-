# -*- coding: utf-8 -*-
"""新假设：token = 加密(人材机索引记录头的 i32 全局 ID)（只读）。

依据：Index 记录头首个 i32 在相邻记录上连续 +1（847785, 847786…），
是自增记录 ID，而非序号；prior 实验只对「编号字符串」加密，从未覆盖此 ID。

对照矩阵：
  明文块 = {LE64(id), BE64(id), LE32(id)+0x00000000, BE32(id)+0, ASCII(id).pad8}
  × 密钥 = 静态候选（含取证默认键 ce d2 ca c7 c1 f5 cf fe）
  × DES / 3DES-24(键重复) × 加密 / 解密
先在首锚点穷举，任一命中再全量复验。
输出 _recon/token_id.txt
"""
from __future__ import annotations

import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

IDX = (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
       r"\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\人材机索引.Index")
OUT = r"D:\dsh\计价软件\_recon"


def parse_index(d: bytes):
    out, i, n = [], 0, len(d)
    while i + 2 < n:
        if i + 6 > n:
            break
        rid = struct.unpack_from("<i", d, i)[0]
        i += 4
        if i >= n:
            break
        lc = d[i]; i += 1
        code = d[i:i + lc]; i += lc
        if i >= n:
            break
        ln = d[i]; i += 1
        name = d[i:i + ln]; i += ln
        if i + 4 > n:
            break
        flag = struct.unpack_from("<i", d, i)[0]; i += 4
        if i >= n:
            break
        lt = d[i]; i += 1
        tok = d[i:i + lt]; i += lt
        try:
            out.append({
                "id": rid,
                "code": code.decode("ascii"),
                "name": name.decode("gbk"),
                "flag": flag,
                "tok": tok.decode("ascii"),
            })
        except UnicodeDecodeError:
            break
    return out


def dec_block(key: bytes, blk: bytes, encrypt: bool) -> bytes:
    """key 8 -> 单 DES；key 24 -> 3DES。块长 8。"""
    alg = algorithms.TripleDES(key)
    c = Cipher(alg, modes.ECB())
    f = c.encryptor() if encrypt else c.decryptor()
    return f.update(blk) + f.finalize()


def blocks_for(rec) -> dict[str, bytes]:
    i32 = rec["id"] & 0xFFFFFFFF
    return {
        "LE64": struct.pack("<q", i32),
        "BE64": struct.pack(">q", i32),
        "LE32p0": struct.pack("<I", i32) + b"\0\0\0\0",
        "BE32p0": struct.pack(">I", i32) + b"\0\0\0\0",
        "ascii_id": str(i32).encode().ljust(8, b"\0")[:8],
    }


KEYS = {
    "default_liufeng": bytes.fromhex("ce d2 ca c7 c1 f5 cf fe"),
    "default_rev": bytes.fromhex("fe cf f5 c1 c7 ca d2 ce"),
    "glodon00": b"Glodon\0\0",
    "glodon_lo": b"glodon\0\0",
    "zero8": b"\0" * 8,
    "12345678": b"12345678",
}


def main() -> int:
    d = open(IDX, "rb").read()
    rows = parse_index(d)
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    p("解析记录 %d 条" % len(rows))
    p("\n== 前 12 条 id 序列（验证是否自增全局 ID）==")
    for r in rows[:12]:
        p("  id=%-9d code=%-10s flag=%-7d tok=%-14s name=%s" % (
            r["id"], r["code"], r["flag"], r["tok"], r["name"][:20]))
    diffs = [rows[i + 1]["id"] - rows[i]["id"] for i in range(min(200, len(rows) - 1))]
    from collections import Counter
    p("  前 200 条相邻差分布 top5:", Counter(diffs).most_common(5))
    p("  id 范围 %d..%d, 唯一 %d" % (
        min(r["id"] for r in rows), max(r["id"] for r in rows), len({r["id"] for r in rows})))

    # 首锚点穷举
    r0 = rows[0]
    blks = blocks_for(r0)
    p("\n== 首锚点 code=%s tok=%s raw=%s ==" % (r0["code"], r0["tok"],
                                              __import__("base64").b64decode(r0["tok"]).hex(" ")))
    target = __import__("base64").b64decode(r0["tok"])
    p("  id=%d  块:" % r0["id"])
    for k, v in blks.items():
        p("    %-10s %s" % (k, v.hex(" ")))

    hits = []
    for kn, k8 in KEYS.items():
        for ksz, key in (("DES", k8), ("3DES", (k8 * 3))):
            for bn, blk in blks.items():
                for enc in (True, False):
                    try:
                        o = dec_block(key, blk, enc)
                    except Exception as e:
                        continue
                    tag = "ENC" if enc else "DEC"
                    if o == target:
                        hits.append((kn, ksz, bn, tag))
                        p("  <<< MATCH key=%s %s %s %s" % (kn, ksz, bn, tag))
                    elif o[:4] == target[:4]:
                        p("  ~ 前4字节同 key=%s %s %s %s -> %s" % (kn, ksz, bn, tag, o.hex(" ")))

    p("\n首锚点命中 %d 个" % len(hits))

    if hits:
        p("\n== 全量复验 %d 条 ==" % len(rows))
        for kn, ksz, bn, tag in set(hits):
            k8 = KEYS[kn]
            key = k8 if ksz == "DES" else k8 * 3
            enc = tag == "ENC"
            ok = 0
            for r in rows:
                tgt = __import__("base64").b64decode(r["tok"])
                if len(tgt) != 8:
                    continue
                if dec_block(key, blocks_for(r)[bn], enc) == tgt:
                    ok += 1
            p("  key=%-16s %-5s %-8s %s -> 命中 %d/%d" % (kn, ksz, bn, tag, ok, len(rows)))
    else:
        p("  → 该假设不成立（ID 明文侧全部不匹配）")

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "token_id.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
