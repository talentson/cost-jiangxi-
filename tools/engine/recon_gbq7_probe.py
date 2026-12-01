# -*- coding: utf-8 -*-
"""检查 GBQ7 pilot 工程是否含定额子目与消耗量明文（只读）。

若该工程套过 2017 江西定额，Bid.GSP 内应出现定额编号、材料名、用量，
即可作为 token 的明文锚点，甚至直接产出消耗量表。
输出 _recon/gbq7_probe.txt
"""
from __future__ import annotations

import io
import os
import re
import sys
import zipfile

sys.stdout.reconfigure(encoding="utf-8")

P = r"D:\dsh\_tmp\gccp_pilot\未命名ZZ_测试_可删除.GBQ7"
OUT = r"D:\dsh\计价软件\_recon"


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    p("文件 %s  %d 字节" % (os.path.basename(P), os.path.getsize(P)))
    if not zipfile.is_zipfile(P):
        p("不是 zip，前 32 字节: %s" % open(P, "rb").read(32).hex(" "))
        os.makedirs(OUT, exist_ok=True)
        open(os.path.join(OUT, "gbq7_probe.txt"), "w", encoding="utf-8").write(buf.getvalue())
        return 1

    z = zipfile.ZipFile(P)
    p("ZIP 条目 %d" % len(z.namelist()))
    for n in z.namelist():
        p("   %-32s %8d" % (n, z.getinfo(n).file_size))

    for n in z.namelist():
        if not (n.endswith(".ini") or n.endswith(".GSP")):
            continue
        d = z.read(n)
        if n.endswith(".ini"):
            p("\n---- %s ----" % n)
            for enc in ("gbk", "utf-8"):
                try:
                    p(d.decode(enc)[:2000])
                    break
                except Exception:
                    pass
            continue
        p("\n---- %s  %d 字节  头 %r ----" % (n, len(d), d[:40]))
        cj = re.findall(rb"(?:[\xb0-\xf7][\xa1-\xfe]){2,}", d)
        uniq = []
        for m in cj:
            try:
                s = m.decode("gbk")
            except Exception:
                continue
            if s not in uniq:
                uniq.append(s)
        p("   可读中文 %d 个，样例: %s" % (len(uniq), uniq[:20]))
        # 定额编号特征：形如 1-1 / 5-23 / A1-1
        codes = re.findall(rb"(?<![0-9A-Za-z])(?:[A-Z]{0,2}\d{1,2}-\d{1,3})(?![0-9A-Za-z])", d)
        p("   定额编号样式命中 %d 次，样例 %s" % (len(codes), codes[:12]))

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "gbq7_probe.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
