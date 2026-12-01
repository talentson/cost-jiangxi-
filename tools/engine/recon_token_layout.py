# -*- coding: utf-8 -*-
"""2017 token 侦察第二步：记录布局 hexdump + 跨册 token 重合 + 浮点解码（只读）。

输出 _recon/token_layout.txt
"""
from __future__ import annotations

import glob
import io
import os
import re
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

GSP_ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
OUT = r"D:\dsh\计价软件\_recon"
TOK_RE = re.compile(rb"-1&([A-Za-z0-9+/=]{12})")


def hexdump(data: bytes, base: int = 0, width: int = 16) -> list[str]:
    lines = []
    for off in range(0, len(data), width):
        chunk = data[off:off + width]
        hexs = " ".join("%02x" % b for b in chunk)
        asc = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append("  %06x  %-47s  %s" % (base + off, hexs, asc))
    return lines


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    books = sorted(glob.glob(os.path.join(GSP_ROOT, "*2017*", "数据")))
    p("2017 册数据目录：")
    for b in books:
        p("  ", os.path.basename(os.path.dirname(b)))

    book_tok = {}
    for d in books:
        name = os.path.basename(os.path.dirname(d))
        for dat in ("人材机数据.dat", "子目数据.dat"):
            fp = os.path.join(d, dat)
            if os.path.exists(fp):
                raw = open(fp, "rb").read()
                toks = set(m.group(1).decode() for m in TOK_RE.finditer(raw))
                book_tok[(name, dat)] = toks
                p("  %-30s %-14s %6d 唯一 token" % (name[:28], dat, len(toks)))

    # 跨册人材机 token 重合
    rc = {k: v for k, v in book_tok.items() if k[1] == "人材机数据.dat"}
    p("\n== 各册人材机 token 两两重合 ==")
    keys = list(rc)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            p("  %s ∩ %s = %d" % (a[0][:12], b[0][:12], len(rc[a] & rc[b])))

    # 房建子目 token 在三册人材机中的覆盖
    zm = next((v for k, v in book_tok.items() if k[1] == "子目数据.dat" and "房屋" in k[0]), None)
    if zm:
        all_rc = set().union(*rc.values())
        p("\n  房建子目 token 被三册人材机并集覆盖: %d / %d" % (len(zm & all_rc), len(zm)))

    # 房建人材机首记录 hexdump
    fj = next(d for d in books if "房屋" in d)
    rc_path = os.path.join(fj, "人材机数据.dat")
    d = open(rc_path, "rb").read()
    p("\n== 人材机数据.dat 前 0x120 字节 hexdump ==")
    buf.write("\n".join(hexdump(d[:0x120])))

    # 前两条记录按 8 字节 double 解码
    p("\n== 前 2 条记录字段浮点/整数解码 ==")
    for off in (0, 0xcd):
        seg = d[off:off + 64]
        p("  @0x%x" % off)
        for i in range(0, 32, 8):
            if len(seg) >= i + 8:
                u = struct.unpack_from("<Q", seg, i)[0]
                f = struct.unpack_from("<d", seg, i)[0]
                lo, hi = struct.unpack_from("<2i", seg, i)
                p("    +%2d Q=%016x  i32=(%d,%d)  double=%.6g" % (i, u, lo, hi, f))

    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, "token_layout.txt")
    open(out, "w", encoding="utf-8").write(buf.getvalue())
    p("\nwritten:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
