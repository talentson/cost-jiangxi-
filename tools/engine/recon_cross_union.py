# -*- coding: utf-8 -*-
"""跨册 union 人材机名称表，实测 2017 子目 token 覆盖率（只读）。

已证实 token 是「跨库全局材料身份」编码（同一 token 在 20 册编号各异、
语义一致），因此各册 人材机索引.Index 的名称可互相补全。
把 20 册的 (token -> name) 合并后，重新测 2017 房建 子目数据.dat 的覆盖率，
与单册基线 13.7% 对比。
输出 _recon/cross_union.txt
"""
from __future__ import annotations

import base64
import collections
import glob
import io
import os
import re
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\定额库"
OUT = r"D:\dsh\计价软件\_recon"
TARGET = (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
          r"\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\子目数据.dat")

TOKPAT = re.compile(rb"[A-Za-z0-9+/]{11}=")


def parse_index(fn):
    d = open(fn, "rb").read()
    rows, i, n = [], 0, len(d)
    while i + 6 < n:
        rid = struct.unpack_from("<i", d, i)[0]; i += 4
        lc = d[i]; i += 1
        code = d[i:i + lc]; i += lc
        ln = d[i]; i += 1
        name = d[i:i + ln]; i += ln
        i += 4
        lt = d[i]; i += 1
        tok = d[i:i + lt]; i += lt
        try:
            rows.append((tok.decode("ascii"), name.decode("gbk")))
        except Exception:
            break
    return rows


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    files = sorted(glob.glob(os.path.join(ROOT, "**", "人材机索引.Index"), recursive=True))
    votes = collections.defaultdict(collections.Counter)
    per_book = {}
    for fn in files:
        try:
            rows = parse_index(fn)
        except Exception:
            continue
        per_book[os.path.relpath(fn, ROOT)] = {t for t, _ in rows}
        for t, nm in rows:
            if nm:
                votes[t][nm] += 1

    best = {t: c.most_common(1)[0][0] for t, c in votes.items()}
    p("合并 %d 册，唯一 token %d 个" % (len(per_book), len(best)))
    multi = sum(1 for c in votes.values() if len(c) > 1)
    p("其中 %d 个 token 在不同册出现不同名称（取众数）\n" % multi)

    data = open(TARGET, "rb").read()
    toks = collections.Counter(m.group(0).decode("ascii") for m in TOKPAT.finditer(data))
    p("目标 子目数据.dat：唯一 token %d 个，总出现 %d 次"
      % (len(toks), sum(toks.values())))

    single = per_book.get(
        r"江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\人材机索引.Index",
        set())
    p("\n单册(2017房建)可解释 token %d 个" % len(single))
    cov1 = sum(c for t, c in toks.items() if t in single)
    p("  按次数覆盖率 %.1f%%" % (100.0 * cov1 / sum(toks.values())))

    cov2 = sum(c for t, c in toks.items() if t in best)
    p("\n跨册 union 可解释 token %d 个" % sum(1 for t in toks if t in best))
    p("  按次数覆盖率 %.1f%%" % (100.0 * cov2 / sum(toks.values())))

    miss = [(t, c) for t, c in toks.most_common() if t not in best]
    p("\n仍未覆盖的高频 token 前 15：")
    for t, c in miss[:15]:
        p("   %-14s ×%d" % (t, c))

    p("\n覆盖样例（命中 token -> 名称）前 15 个高频：")
    shown = 0
    for t, c in toks.most_common():
        if t in best:
            p("   %-14s ×%-5d %s" % (t, c, best[t]))
            shown += 1
            if shown >= 15:
                break

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "cross_union.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
