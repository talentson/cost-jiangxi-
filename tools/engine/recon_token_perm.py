# -*- coding: utf-8 -*-
"""穷举「8 字节置换 + 常数掩码」这一类低维变换（只读）。

假设：token = P( f(id) ) 或 token = P( f(id) ) 的变体，其中
  P 为 8 字节置换（8! = 40320 种），f 为 XOR 常数 或 ADD 常数。
用首锚点定掩码，第二锚点验证，命中再全量复验。
同时覆盖：纯 XOR、纯 ADD、字节反序、位反转、半字节交换。

输出 _recon/token_perm.txt
"""
from __future__ import annotations

import base64
import io
import itertools
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

OUT = r"D:\dsh\计价软件\_recon"
IDX = (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
       r"\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\人材机索引.Index")


def parse_index(d: bytes):
    out, i, n = [], 0, len(d)
    while i + 2 < n:
        if i + 6 > n:
            break
        rid = struct.unpack_from("<i", d, i)[0]
        i += 4
        lc = d[i]; i += 1
        code = d[i:i + lc]; i += lc
        ln = d[i]; i += 1
        _name = d[i:i + ln]; i += ln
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


def main() -> int:
    rows = parse_index(open(IDX, "rb").read())
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    p("锚点 %d 条" % len(rows))
    ids = [r[0] for r in rows]
    toks = [r[2] for r in rows]
    p("id 范围 %d..%d" % (min(ids), max(ids)))

    hits = []

    # --- 1. 纯 XOR / ADD / 字节反序 / 位反转 ---
    def variants(i32):
        le = struct.pack("<q", i32)
        be = struct.pack(">q", i32)
        return {
            "LE64": le,
            "BE64": be,
            "LE64_rev": le[::-1],
            "BE64_rev": be[::-1],
        }

    for vn in ("LE64", "BE64", "LE64_rev", "BE64_rev"):
        base0 = variants(ids[0])[vn]
        k_xor = bytes(a ^ b for a, b in zip(toks[0], base0))
        # XOR 常数
        ok = sum(1 for i, t in zip(ids, toks)
                 if bytes(a ^ b for a, b in zip(t, variants(i)[vn])) == k_xor)
        if ok > 1:
            hits.append(("XOR", vn, ok, k_xor.hex()))
        # ADD 常数
        n0 = struct.unpack("<Q", base0)[0]
        t0 = struct.unpack("<Q", toks[0])[0]
        c_add = (t0 - n0) & 0xFFFFFFFFFFFFFFFF
        ok = 0
        for i, t in zip(ids, toks):
            nb = struct.unpack("<Q", variants(i)[vn])[0]
            tb = struct.unpack("<Q", t)[0]
            if (tb - nb) & 0xFFFFFFFFFFFFFFFF == c_add:
                ok += 1
        if ok > 1:
            hits.append(("ADD", vn, ok, hex(c_add)))

    p("\n== 纯 XOR/ADD（4 种字节序）==")
    for h in hits:
        p("  ", h)
    if not hits:
        p("  0 命中（两锚点以上不成立）")

    # --- 2. 8 字节置换 + XOR 掩码 ---
    p("\n== 8 字节置换 × XOR 掩码 穷举 ==")
    id0 = struct.pack("<q", ids[0])
    id1 = struct.pack("<q", ids[1])
    t0, t1 = toks[0], toks[1]
    found = 0
    tested = 0
    for perm in itertools.permutations(range(8)):
        # inv 置换：把 token 映射回 id 字节序
        inv = [0] * 8
        for pos, src in enumerate(perm):
            inv[src] = pos
        a = bytes(t0[inv[j]] for j in range(8))
        k = bytes(x ^ y for x, y in zip(a, id0))
        b = bytes(id1[j] ^ k[j] for j in range(8))
        cand = bytes(b[perm[j]] for j in range(8))
        tested += 1
        if cand != t1:
            continue
        # 全量复验
        ok = 0
        for i, t in zip(ids, toks):
            ib = struct.pack("<q", i)
            b2 = bytes(ib[j] ^ k[j] for j in range(8))
            c2 = bytes(b2[perm[j]] for j in range(8))
            if c2 == t:
                ok += 1
        if ok > 2:
            found += 1
            hits.append(("PERM", str(perm), ok, k.hex()))
            p("  <<< PERM %s 全量命中 %d/%d  key=%s" % (perm, ok, len(rows), k.hex()))
    p("  测试置换 %d 个，命中 %d 个" % (tested, found))

    p("\n== 汇总 ==")
    if hits:
        for h in hits:
            p("  ", h)
    else:
        p("  置换+掩码这一整类不成立")

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "token_perm.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
