# -*- coding: utf-8 -*-
"""检查 GBQ4(GrandSoft) 版 2017 江西定额库是否为明文老格式（只读）。

若 人材机索引1.Index / 子目数据1.dat 中能直接读出材料名与用量，
则无需再解 token。输出 _recon/gbq4_db_probe.txt
"""
from __future__ import annotations

import io
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

D = (r"D:\Program Files (x86)\GrandSoft\数据库\江西\定额库\江西2017序列定额"
     r"\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据")
OUT = r"D:\dsh\计价软件\_recon"
FILES = ["人材机索引1.Index", "人材机数据1.dat", "子目索引1.Index", "子目数据1.dat"]


def hexdump(b: bytes, n: int = 160):
    out = []
    for i in range(0, min(n, len(b)), 16):
        ch = b[i:i + 16]
        asc = "".join(chr(x) if 32 <= x < 127 else "." for x in ch)
        out.append("   %08X  %-47s  %s" % (i, ch.hex(" "), asc))
    return "\n".join(out)


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    for fn in FILES:
        fp = os.path.join(D, fn)
        if not os.path.isfile(fp):
            p("\n缺失 %s" % fn)
            continue
        b = open(fp, "rb").read()
        p("\n" + "=" * 72)
        p("%s  %d 字节" % (fn, len(b)))
        p("=" * 72)
        p(hexdump(b))

        cj = re.findall(rb"(?:[\xb0-\xf7][\xa1-\xfe]){2,}", b)
        uniq = []
        for m in cj:
            try:
                s = m.decode("gbk")
            except Exception:
                continue
            if s not in uniq:
                uniq.append(s)
        p("  GBK 中文唯一串 %d 个，前 25: %s" % (len(uniq), uniq[:25]))

        toks = re.findall(rb"[A-Za-z0-9+/]{11}=", b)
        p("  base64 形态 token %d 个（唯一 %d），样例 %s"
          % (len(toks), len(set(toks)), [t.decode() for t in toks[:5]]))

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "gbq4_db_probe.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
