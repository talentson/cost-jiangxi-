# -*- coding: utf-8 -*-
r"""重号性质核对（只读）：跨库重号 vs 同库重号。

为什么重要：`_lookup_quota` 是 `... WHERE 库=? AND 编号=? LIMIT 1`，
同库内若有两条不同基价的行，取到哪一条由行序决定——**静默的任意值**。

用法：python tools\real\list_cross_lib_price_conflicts.py
"""
import sqlite3
import sys
from collections import defaultdict


def main() -> int:
    c = sqlite3.connect("file:out/sjms_quota.sqlite?mode=ro", uri=True)
    by_code = defaultdict(list)
    for lib, no, base in c.execute(
            "SELECT 库, 编号, \"基价\" FROM quota "
            "WHERE TRIM(COALESCE(编号,''))<>'' AND TRIM(COALESCE(编号,''))<>''"):
        by_code[no].append((lib, base))

    cross, same = [], []
    for no, rows in by_code.items():
        if len(rows) < 2:
            continue
        libs = {l for l, _ in rows}
        (cross if len(libs) > 1 else same).append((no, rows))

    print("跨库重号（同一编号出现在 ≥2 个库）%d 个" % len(cross))
    for no, rows in cross[:5]:
        print("   %-12s %s" % (no, rows))

    print("\n同库重号（同一库内同编号多行）%d 个" % len(same))
    bad = [(no, rows) for no, rows in same if len({str(b) for _, b in rows}) > 1]
    print("   其中同库内**基价不同** %d 个（LIMIT 1 会静默取一条）：" % len(bad))
    libc = defaultdict(int)
    for no, rows in bad:
        libc[rows[0][0]] += 1
    print("   按库：%s" % dict(libc))
    for no, rows in bad[:8]:
        print("   %-12s %s" % (no, rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
