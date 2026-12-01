# -*- coding: utf-8 -*-
"""分析广联达工程备份 SVN 仓库的 revision 内容（只读）。

判断 rev1/rev3 里是否含真实 GBQ 工程（ZIP/GSPModel）及可读中文，
以确认能否从工程备份中取出「子目 -> 人材机 -> 用量」明文。
输出 _recon/svn_rev.txt
"""
from __future__ import annotations

import io
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

BASE = r"D:\广联达工程备份\Repository\db"
OUT = r"D:\dsh\计价软件\_recon"


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    for rev in ("0", "1", "2", "3"):
        path = os.path.join(BASE, "revs", "0", rev)
        if not os.path.isfile(path):
            continue
        b = open(path, "rb").read()
        p("\n" + "=" * 20 + " rev %s  %d 字节" % (rev, len(b)))
        p("  head: %r" % b[:110])
        for sig, nm in ((b"PK\x03\x04", "ZIP"), (b"GSPModel", "GSPModel"),
                        (b"\x1f\x8b\x08", "gzip"), (b"7zipfilestream", "7zstream")):
            p("  %-12s %d" % (nm, b.count(sig)))
        cj = re.findall(rb"(?:[\xb0-\xf7][\xa1-\xfe]){3,}", b)
        uniq = []
        for m in cj:
            try:
                s = m.decode("gbk")
            except Exception:
                continue
            if s not in uniq:
                uniq.append(s)
        p("  CJK 唯一串 %d 个，前 12: %s" % (len(uniq), uniq[:12]))

        # revprops 里的提交说明
        rp = os.path.join(BASE, "revprops", "0", rev)
        if os.path.isfile(rp):
            p("  revprops: %r" % open(rp, "rb").read()[:300])

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "svn_rev.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
