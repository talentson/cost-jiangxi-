# -*- coding: utf-8 -*-
"""按专业抽样评估「推荐」覆盖率（含定额库 + 定额书 OCR），可指定编码前缀。

用法：python tools/engine/measure_ocr_coverage.py --prefix 01 [--n 120]
"""
from __future__ import annotations

import sys

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")

import sqlite3  # noqa: E402

from tools.engine.quota_suggest import suggest  # noqa: E402

DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"


def main() -> int:
    prefix = "01"
    n = 120
    for i, a in enumerate(sys.argv):
        if a == "--prefix":
            prefix = sys.argv[i + 1]
        if a == "--n":
            n = int(sys.argv[i + 1])
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute('SELECT "项目编码","项目名称","计量单位" FROM std13_bill '
                       'WHERE "项目编码" LIKE ? LIMIT ?', (prefix + "%", n)).fetchall()
    con.close()
    stat = {"≥70": 0, "50-70": 0, "30-50": 0, "<30": 0}
    for code, name, unit in rows:
        r = suggest(code, name or "", k=1, unit_hint=unit or "")
        sc = r[0].score if r else 0
        key = "≥70" if sc >= 70 else ("50-70" if sc >= 50 else ("30-50" if sc >= 30 else "<30"))
        stat[key] += 1
    good = stat["≥70"] + stat["50-70"]
    withbase = 0
    for code, name, unit in rows:
        r = suggest(code, name or "", k=3, unit_hint=unit or "")
        if any(x.base and x.base > 0 for x in r):
            withbase += 1
    print("前缀 %s｜抽样 %d｜≥50 %d (%.1f%%)｜有基价 %d (%.1f%%)｜分布 %s"
          % (prefix, len(rows), good, 100.0 * good / max(len(rows), 1),
             withbase, 100.0 * withbase / max(len(rows), 1), stat))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
