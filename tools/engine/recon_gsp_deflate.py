# -*- coding: utf-8 -*-
"""验证 GSP 体是否只是压缩（zlib/lzma/bz2）而非加密（只读）。

已知 GSP 头：`\\rGSPModel File` + u32 版本 + u32 文件长 + 两个偏移 + ...
其后为数据。若只是压缩，在任意偏移试 zlib/lzma/bz2 解压即可命中。
输出 _recon/gsp_deflate.txt
"""
from __future__ import annotations

import bz2
import io
import lzma
import os
import sys
import zipfile
import zlib

sys.stdout.reconfigure(encoding="utf-8")

SRC = r"D:\dsh\_tmp\gccp_pilot\未命名ZZ_测试_可删除.GBQ7"
OUT = r"D:\dsh\计价软件\_recon"
NAMES = ["GSPFiles/Bid.GSP", "GSPFiles/FuncData.GSP", "GSPFiles/BidEditorGBQ.GSP"]


def try_all(d: bytes, start: int, limit: int = 4):
    """从 start 起尝试解压，返回 (算法, 解出长度, 前 64 字节)。"""
    blob = d[start:]
    for nm, fn in (("zlib", lambda x: zlib.decompress(x)),
                   ("raw-deflate", lambda x: zlib.decompress(x, -15)),
                   ("lzma", lambda x: lzma.decompress(x)),
                   ("bz2", lambda x: bz2.decompress(x))):
        try:
            r = fn(blob)
            if len(r) > 64:
                return nm, len(r), r[:64]
        except Exception:
            continue
    return None


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    z = zipfile.ZipFile(SRC)
    for name in NAMES:
        d = z.read(name)
        p("\n" + "=" * 22 + " %s  %d 字节" % (name, len(d)))
        p("  头: %s" % d[:64].hex(" "))

        # 1) 扫描 zlib 魔数位置
        cands = []
        for sig in (b"\x78\x9c", b"\x78\x01", b"\x78\xda", b"\xfd7zXZ"):
            st = 0
            while True:
                i = d.find(sig, st)
                if i < 0 or len(cands) > 40:
                    break
                cands.append(i)
                st = i + 1
        p("  zlib/lzma 魔数候选位置 %d 个: %s" % (len(cands), cands[:12]))

        # 2) 在头部偏移处尝试
        offs = sorted(set([0x0E, 0x12, 0x16, 0x1E, 0x22, 0x24, 0x2A] + cands[:20]))
        hit = 0
        for o in offs:
            if o >= len(d):
                continue
            r = try_all(d, o)
            if r:
                nm, ln, head = r
                p("  偏移 0x%X 解压成功 %s -> %d 字节, 前64: %r" % (o, nm, ln, head))
                hit += 1
                if hit >= 6:
                    break
        if not hit:
            # 3) 全扫描（限前 4KB 内每字节试 zlib）
            p("  头部偏移全部失败，扫描前 2KB 逐个 zlib 尝试…")
            for o in range(0, min(2048, len(d))):
                try:
                    r = zlib.decompressobj().decompress(d[o:o + 65536])
                    if len(r) > 128:
                        p("    0x%X zlib 解出 %d 字节: %r" % (o, len(r), r[:64]))
                        hit += 1
                        break
                except Exception:
                    continue
            if not hit:
                p("  => 结论：GSP 体既非 zlib 也非 lzma/bz2，属加密或专有编码")

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "gsp_deflate.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
