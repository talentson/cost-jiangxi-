# -*- coding: utf-8 -*-
"""2017 token 侦察第三步：盘点辅助文件头与索引结构（只读）。

重点：人材机索引.Index 是否携带内部编号；.datEx/.IndexEx 与 .dat/.Index 的关系；
GSP/TBL 文件头。输出 _recon/token_files.txt
"""
from __future__ import annotations

import glob
import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

BOOK = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)"
OUT = r"D:\dsh\计价软件\_recon"


def hexdump(data: bytes, n: int = 96) -> list[str]:
    lines = []
    for off in range(0, min(len(data), n), 16):
        c = data[off:off + 16]
        lines.append("  %06x  %-47s  %s" % (
            off, " ".join("%02x" % b for b in c),
            "".join(chr(b) if 32 <= b < 127 else "." for b in c)))
    return lines


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    targets = [
        r"数据\人材机索引.Index",
        r"数据\子目索引.Index",
        r"数据\子目数据.datEx",
        r"数据\子目索引.IndexEx",
        r"数据\人材机基本数据.GSP",
        r"数据\子目基本数据.GSP",
        r"数据\NormItemRelation.TBL",
        r"数据\人材机分组数据.dat",
        r"数据\人材机分组索引.Index",
        r"数据\option.ini",
    ]
    for rel in targets:
        fp = os.path.join(BOOK, rel)
        if not os.path.exists(fp):
            p("MISSING", rel)
            continue
        d = open(fp, "rb").read()
        p("\n===== %s  (%d bytes) =====" % (rel, len(d)))
        if rel.endswith(".ini"):
            p(d.decode("gbk", errors="replace"))
            continue
        p("\n".join(hexdump(d, 128)))
        # 前 4 字节整数解释
        if len(d) >= 4:
            p("  i32@0=%d  u32@0=%d  magic=%s" % (
                struct.unpack_from("<i", d, 0)[0],
                struct.unpack_from("<I", d, 0)[0], d[:4].hex(" ")))

    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, "token_files.txt")
    open(out, "w", encoding="utf-8").write(buf.getvalue())
    p("\nwritten:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
