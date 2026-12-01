# -*- coding: utf-8 -*-
"""用 UTF-16LE 字面量与记录体格式指纹重新定位 token 解析代码（只读）。

前几轮只用 GBK/ASCII 搜「人材机索引」等，但 Glodon 基于 Qt，字面量多为
UTF-16LE，故 reader 一直没被认出。本脚本同时搜：
  A) UTF-16LE：人材机 / 人材机索引 / 子目 / 消耗量 / 定额库 / customToken / DispenseKey
  B) ASCII/GBK 指纹：-1&  /  1=-1&  /  |2=-1&  /  #1=  /  NormItemRelation
输出 _recon/find_utf16.txt
"""
from __future__ import annotations

import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOTS = [
    r"D:\Program Files\Glodon\GCCP\6.0-X64",
    r"D:\Program Files\Glodon\GCCP\7.0-X64",
]
OUT = r"D:\dsh\计价软件\_recon"

U16 = ["人材机", "人材机索引", "人材机数据", "子目", "子目数据", "消耗量",
       "定额库", "customToken", "DispenseKey", "定额", "含量"]
U16_NEEDLES = [(s, s.encode("utf-16-le")) for s in U16]
A8 = ["-1&", "1=-1&", "|2=-1&", "#1=", "NormItemRelation", "IndexEx"]
A8_NEEDLES = [(s, s.encode("ascii")) for s in A8]


def walk(root):
    for dp, dns, fns in os.walk(root):
        for fn in fns:
            low = fn.lower()
            if low.endswith((".dll", ".exe", ".ocx", ".qml", ".js")):
                yield os.path.join(dp, fn)


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    seen, rows = set(), []
    nfile = 0
    for root in ROOTS:
        if not os.path.isdir(root):
            continue
        for path in walk(root):
            rp = os.path.realpath(path)
            if rp in seen:
                continue
            seen.add(rp)
            nfile += 1
            try:
                data = open(path, "rb").read()
            except Exception:
                continue
            u16hit = [(nm, data.count(k)) for nm, k in U16_NEEDLES if data.count(k)]
            a8hit = [(nm, data.count(k)) for nm, k in A8_NEEDLES if data.count(k)]
            if u16hit or a8hit:
                rows.append((os.path.basename(path), len(data), path, u16hit, a8hit))

    p("扫描 %d 个模块，命中 %d 个\n" % (nfile, len(rows)))

    p("=" * 78)
    p("A. 命中记录体格式指纹（-1& / 1=-1& / |2=-1& / #1=）的模块 —— 解析器候选")
    p("=" * 78)
    fp = [r for r in rows if any(nm in ("-1&", "1=-1&", "|2=-1&", "#1=") for nm, _ in r[4])]
    fp.sort(key=lambda r: -sum(c for nm, c in r[4] if nm in ("-1&", "1=-1&", "|2=-1&", "#1=")))
    for fn, size, path, _, a8 in fp[:20]:
        detail = ", ".join("%s×%d" % kv for kv in a8)
        p("  %-32s %9d  %s" % (fn, size, detail))
        p("      %s" % path)
    if not fp:
        p("  （无）")

    p("\n" + "=" * 78)
    p("B. 命中 UTF-16LE「人材机/子目/消耗量」的模块 —— 库访问候选")
    p("=" * 78)
    u = [r for r in rows if r[3]]
    u.sort(key=lambda r: -sum(c for _, c in r[3]))
    for fn, size, path, u16, _ in u[:20]:
        detail = ", ".join("%s×%d" % kv for kv in u16)
        p("  %-32s %9d  %s" % (fn, size, detail))
        p("      %s" % path)
    if not u:
        p("  （无）")

    p("\n" + "=" * 78)
    p("C. customToken / DispenseKey 出现位置明细")
    p("=" * 78)
    for fn, size, path, u16, _ in rows:
        for nm, c in u16:
            if nm in ("customToken", "DispenseKey"):
                p("  %-30s %-12s ×%d" % (fn, nm, c))
                p("      %s" % path)

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "find_utf16.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
