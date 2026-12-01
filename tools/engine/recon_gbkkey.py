# -*- coding: utf-8 -*-
"""以 DLL 内所有「8 字节 = 4 个 GBK 汉字」子串作 DES 密钥，验证 token（只读）。

依据：GNDBEngine64 0x180080A6B 处的 DES 密钥 c1 f5 ba e9 d5 c5 d0 dc 的
GBK 读法正是「刘洪张熊」四个汉字 —— 广联达惯用人名串作硬编码密钥。
此前字典攻击只扫 ASCII 串，漏掉了 GBK 汉字串。
先以首条锚点单点判定，命中后再全量验证。
输出 _recon/gbkkey.txt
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
BIN = r"D:\Program Files\Glodon\GCCP\6.0-X64\Bin"
OUT = r"D:\dsh\计价软件\_recon"

SCAN = [
    r"D:\Program Files\Glodon\GCCP\6.0-X64\Construction\16\Core\GNDBEngine64.dll",
    r"D:\Program Files\Glodon\GCCP\6.0-X64\Bin\GLDCrypt.dll",
    r"D:\Program Files\Glodon\GCCP\6.0-X64\Construction\16\Core\BaseBizModule64.dll",
    r"D:\Program Files\Glodon\GCCP\6.0-X64\Bin\GSP.dll",
    r"D:\Program Files\Glodon\GCCP\6.0-X64\Bin\GSPEngine.dll",
]

CODE, TOK = b"00010104", base64.b64decode("wznzD/urwb8=")


def des8(data: bytes, key: bytes, decrypt: bool) -> bytes:
    c = Cipher(algorithms.TripleDES(key * 3), modes.ECB())
    ctx = c.decryptor() if decrypt else c.encryptor()
    return ctx.update(data) + ctx.finalize()


def is_gbk_hanzi(pair: bytes) -> bool:
    return 0xB0 <= pair[0] <= 0xF7 and 0xA1 <= pair[1] <= 0xFE


def collect_keys(path: str):
    b = open(path, "rb").read()
    n = len(b)
    found = set()
    for i in range(n - 8):
        ok = True
        for j in (0, 2, 4, 6):
            if not is_gbk_hanzi(b[i + j:i + j + 2]):
                ok = False
                break
        if ok:
            found.add(bytes(b[i:i + 8]))
    return found


def parse_index():
    d = open(IDX, "rb").read()
    rows, i, n = [], 0, len(d)
    while i + 6 < n:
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
            rows.append((code, raw))
    return rows


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    keys = set()
    for path in SCAN:
        if not os.path.isfile(path):
            continue
        k = collect_keys(path)
        p("%-24s 候选键 %d" % (os.path.basename(path), len(k)))
        keys |= k
    p("合计唯一 GBK 8 字节候选键 %d\n" % len(keys))

    p("锚点 code=%s  token=%s\n" % (CODE.decode(), TOK.hex(" ")))

    hits = []
    for key in keys:
        for dec in (False, True):
            try:
                if dec:
                    if des8(TOK, key, True)[:8] == CODE:
                        hits.append((key, "解token得code"))
                else:
                    if des8(CODE, key, False) == TOK:
                        hits.append((key, "加code得token"))
            except Exception:
                pass

    if hits:
        p("!! 单点命中 %d 个：" % len(hits))
        for key, how in hits[:10]:
            p("   key=%s (%s)  %s" % (key.hex(" "), key.decode("gbk", "replace"), how))
        p("\n== 全量验证 ==")
        rows = parse_index()
        for key, how in hits[:5]:
            ok = 0
            for code, raw in rows:
                try:
                    got = des8(raw, key, True) if how.startswith("解") else des8(code, key, False)
                except Exception:
                    continue
                if got[:8] == (code if how.startswith("解") else raw):
                    ok += 1
            p("   %s  %d / %d" % (key.decode("gbk", "replace"), ok, len(rows)))
    else:
        p("全部 %d 个 GBK 候选键 × 2 方向，单点均未命中。" % len(keys))

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "gbkkey.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
