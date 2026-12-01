# -*- coding: utf-8 -*-
"""在 GCCP Bin 全量二进制里定位「定额库 reader」所在的模块（只读）。

思路：token 的编解码不在 GWPBase64（那是通用工具），而在真正读
`人材机索引.Index` / `子目数据.dat` 的模块里。搜索这些文件名/字段名
的 GBK 与 ASCII 字面量，命中者即 reader 候选。
输出 _recon/find_reader.txt
"""
from __future__ import annotations

import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

BINS = [
    r"D:\Program Files\Glodon\GCCP\6.0-X64\Bin",
    r"D:\Program Files\Glodon\GCCP\7.0-X64\Bin",
    r"D:\Program Files\Glodon\GCCP\6.0-X64",
]
OUT = r"D:\dsh\计价软件\_recon"

NEEDLES = [
    "人材机索引".encode("gbk"),
    "子目索引".encode("gbk"),
    "人材机数据".encode("gbk"),
    "子目数据".encode("gbk"),
    "消耗量".encode("gbk"),
    "定额库".encode("gbk"),
    "人材机分组".encode("gbk"),
    b"NormItemRelation",
    b"IndexEx",
    b".Index",
    b"dataCompression",
    b"dataEncryption",
]


def walk(root):
    for dp, dns, fns in os.walk(root):
        for fn in fns:
            low = fn.lower()
            if low.endswith((".dll", ".exe", ".ocx")):
                yield os.path.join(dp, fn)


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    seen = set()
    hits = {}
    for root in BINS:
        if not os.path.isdir(root):
            p("跳过（不存在）%s" % root)
            continue
        for path in walk(root):
            rp = os.path.realpath(path)
            if rp in seen:
                continue
            seen.add(rp)
            try:
                data = open(path, "rb").read()
            except Exception:
                continue
            found = []
            for nd in NEEDLES:
                c = data.count(nd)
                if c:
                    found.append((nd, c))
            if found:
                hits.setdefault(os.path.basename(path), []).append((path, len(data), found))

    p("扫描文件数 %d，命中文件数 %d\n" % (len(seen), len(hits)))
    rank = []
    for fn, lst in hits.items():
        for path, size, found in lst:
            score = sum(c for _, c in found)
            rank.append((score, fn, size, path, found))
    rank.sort(reverse=True)
    for score, fn, size, path, found in rank[:40]:
        detail = ", ".join("%s×%d" % (nd.decode("gbk", "replace"), c) for nd, c in found)
        p("%6d  %-34s %9d  %s" % (score, fn, size, detail))
        p("        %s" % path)

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "find_reader.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
