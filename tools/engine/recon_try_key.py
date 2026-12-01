# -*- coding: utf-8 -*-
"""用反汇编取得的 DES 密钥验证 token（只读）。

密钥来自 GNDBEngine64.dll 0x180080A6B/0x180080A73 的两条立即数：
    0xE9BAF5C1, 0xDCD0C5D5  ->  小端 8 字节 c1 f5 ba e9 d5 c5 d0 dc
调用形态 DES(str, strlen, key, false)，单块 ECB。
验证：DES 解密锚点 token 是否得到 8 位定额编号；并统计全量命中率。
输出 _recon/try_key.txt
"""
from __future__ import annotations

import base64
import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

IDX = (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
       r"\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\人材机索引.Index")
OUT = r"D:\dsh\计价软件\_recon"

KEYS = {
    "A_rsp40": bytes.fromhex("c1f5bae9d5c5d0dc"),
    "A_rev": bytes.fromhex("dcd0c5d5e9baf5c1"),
}
ANCHOR = ("wznzD/urwb8=", "00010104", "综合工日")


def des(data: bytes, key: bytes, decrypt: bool) -> bytes:
    c = Cipher(algorithms.TripleDES(key) if len(key) == 24 else algorithms.TripleDES(key * 3),
               modes.ECB())
    ctx = c.decryptor() if decrypt else c.encryptor()
    return ctx.update(data) + ctx.finalize()


def parse_index():
    d = open(IDX, "rb").read()
    rows, i, n = [], 0, len(d)
    while i + 6 < n:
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
        except Exception:
            break
        rows.append((code.decode("ascii", "replace"), name.decode("gbk", "replace"), raw))
    return rows


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    tok_s, code_s, name_s = ANCHOR
    raw = base64.b64decode(tok_s)
    p("锚点 token=%s  原始 8 字节 = %s" % (tok_s, raw.hex(" ")))
    p("期望编号 = %s   名称 = %s" % (code_s, name_s))
    p("密钥 GBK 读法: %s / %s"
      % (KEYS["A_rsp40"].decode("gbk", "replace"), KEYS["A_rev"].decode("gbk", "replace")))
    p("")

    # 方向二：明文 -> token（DESEncrypt 的真实用法）
    plains = {
        "code8": code_s.encode(),
        "name_gbk_pad0": name_s.encode("gbk").ljust(8, b"\0"),
        "name_gbk_padsp": name_s.encode("gbk").ljust(8, b" "),
        "code+name": (code_s + name_s).encode("gbk"),
        "code4x2": code_s.encode()[4:],
    }
    p("== 明文 -> token 方向 ==")
    hit = None
    for kn, key in KEYS.items():
        for pn, pt in plains.items():
            blk = pt[:8].ljust(8, b"\0")
            try:
                c = des(blk, key, False)
            except Exception as e:
                p("  %s %s 异常 %s" % (kn, pn, e))
                continue
            mk = ""
            if c == raw:
                mk = "   <<<<<<<<<< MATCH"
                hit = (kn, pn)
            p("  %-8s %-14s %-22r -> %s%s" % (kn, pn, blk, c.hex(" "), mk))
        p("")

    if hit:
        p("命中：%s / %s" % hit)

    # 方向一（保留）：token -> 明文
    p("\n== token -> 明文 方向 ==")
    best = None
    for kn, key in KEYS.items():
        for dec in (True, False):
            try:
                out = des(raw, key, dec)
            except Exception as e:
                p("%-8s decrypt=%s 异常 %s" % (kn, dec, e))
                continue
            tag = "解" if dec else "加"
            p("%-8s %s key=%s  ->  %s  | GBK=%r"
              % (kn, tag, key.hex(" "), out.hex(" "), out.decode("gbk", "replace")))
            if code_s.encode() in out or name_s.encode("gbk") in out:
                p("        <<<<<<<<<<  命中明文  ")
                best = (kn, dec, key)
        p("")

    if best:
        kn, dec, key = best
        rows = parse_index()
        ok = 0
        p("用 %s (decrypt=%s) 验证全量 %d 条：" % (kn, dec, len(rows)))
        for code, name, rw in rows:
            if len(rw) != 8:
                continue
            try:
                o = des(rw, key, dec)
            except Exception:
                continue
            if o == code.encode() or o.rstrip(b"\0") == code.encode():
                ok += 1
        p("  编号完全匹配 %d / %d" % (ok, len(rows)))
    else:
        p("两个候选密钥的加/解方向均未产出锚点明文。")

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "try_key.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
