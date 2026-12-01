# -*- coding: utf-8 -*-
"""解剖 GBQ4 版 2017 江西定额库的明文记录结构（只读）。

已知：
  子目索引1.Index  记录 = i32 id + 1B len + 编号 + 4B + i32 偏移
  子目数据1.dat    明文含 子目名(GBK)、单位("10m3")、double 基价
本脚本按索引偏移切记录并逐字节 dump 前 3 条，用于确定
「子目 -> 人材机引用 + 用量」的字段位置。
输出 _recon/gbq4_records.txt
"""
from __future__ import annotations

import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

D = (r"D:\Program Files (x86)\GrandSoft\数据库\江西\定额库\江西2017序列定额"
     r"\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据")
OUT = r"D:\dsh\计价软件\_recon"


def parse_index(fn):
    d = open(fn, "rb").read()
    rows, i, n = [], 0, len(d)
    while i + 10 <= n:
        rid = struct.unpack_from("<i", d, i)[0]; i += 4
        ln = d[i]; i += 1
        if ln == 0 or ln > 40 or i + ln + 8 > n:
            break
        code = d[i:i + ln]; i += ln
        mid = d[i:i + 4]; i += 4
        off = struct.unpack_from("<i", d, i)[0]; i += 4
        try:
            rows.append((rid, code.decode("ascii"), mid.hex(), off))
        except Exception:
            break
    return rows


def dump(b: bytes, base: int, n: int):
    out = []
    for i in range(0, min(n, len(b) - base), 16):
        ch = b[base + i: base + i + 16]
        asc = "".join(chr(x) if 32 <= x < 127 else "." for x in ch)
        out.append("   %06X  %-47s  %s" % (base + i, ch.hex(" "), asc))
    return "\n".join(out)


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    idx = parse_index(os.path.join(D, "子目索引1.Index"))
    p("子目索引1.Index 记录 %d 条；前 10 条：" % len(idx))
    for r in idx[:10]:
        p("   id=%-5d code=%-8s mid=%s off=%d" % r)

    data = open(os.path.join(D, "子目数据1.dat"), "rb").read()
    p("\n子目数据1.dat %d 字节" % len(data))

    for k in range(min(3, len(idx) - 1)):
        rid, code, mid, off = idx[k]
        nxt = idx[k + 1][3]
        seg = data[off:nxt]
        p("\n" + "=" * 74)
        p("记录[%d] code=%s id=%d  偏移 %d..%d  长度 %d" % (k, code, rid, off, nxt, len(seg)))
        p("=" * 74)
        p(dump(seg, 0, min(len(seg), 320)))

        # 提取可读 GBK 文本段
        texts = []
        i = 0
        while i < len(seg) - 2:
            ln = seg[i]
            if 2 <= ln <= 80 and i + 1 + ln <= len(seg):
                try:
                    s = seg[i + 1:i + 1 + ln].decode("gbk")
                    if all(0x20 <= ord(c) or "\u4e00" <= c <= "\u9fff" for c in s) and \
                            any("\u4e00" <= c <= "\u9fff" for c in s):
                        texts.append((i, ln, s))
                except Exception:
                    pass
            i += 1
        p("  可读文本段 %d 个:" % len(texts))
        for t in texts[:15]:
            p("     @0x%-4X len=%-3d %s" % t)

        # 提取 double（合理的正数）
        ds = []
        for i in range(0, len(seg) - 8):
            v = struct.unpack_from("<d", seg, i)[0]
            if 1e-6 < abs(v) < 1e9 and not (abs(v - round(v)) < 1e-12 and abs(v) > 1e7):
                ds.append((i, v))
        p("  疑似 double 值 %d 个（前 12）:" % len(ds))
        for i, v in ds[:12]:
            p("     @0x%-4X %.6g" % (i, v))

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "gbq4_records.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
