# -*- coding: utf-8 -*-
"""缺口溯源：对每个缺口，在全量原始解析库（quota_book_ocr）里找最相似的定额并给出册/页。

用途：判断「书里到底有没有这个子目」，而不是只看生产层。
产出 docs/reference/组价缺口溯源.md
"""
from __future__ import annotations

import datetime
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")

from rapidfuzz import fuzz  # noqa: E402

from tools.engine.plan_price import plans_for      # noqa: E402
from tools.engine.quota_suggest import suggest     # noqa: E402

DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
OUT = r"D:/dsh/计价软件/docs/reference/组价缺口溯源.md"


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    bills = con.execute(
        "SELECT DISTINCT 清单编码, 名称 FROM gbq_project_boq WHERE trim(ifnull(清单编码,''))<>''"
    ).fetchall()
    pool = con.execute("SELECT 书,册,页,名称 FROM quota_book_ocr").fetchall()
    con.close()

    rows = []
    for code, name in bills:
        if plans_for(code, limit_sources=1):
            continue
        cand = suggest(code, name or "", k=3)
        if any(c.score >= 50 for c in cand):
            continue
        best = []
        for book, vol, page, nm in pool:
            sc = fuzz.token_set_ratio(name or "", nm or "")
            if sc >= 70:
                best.append((sc, book, vol, page, nm))
        best.sort(reverse=True)
        rows.append((code, (name or "")[:16], best[:3]))

    lines = ["# 组价缺口溯源（回到原始解析库找近似定额）", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             f"- 缺口：{len(rows)} 条；相似度≥70 视为「书里可能有」", "",
             "| 清单编码 | 名称 | 最相似定额（书/册/页/名） | 相似度 |",
             "|---|---|---|---|"]
    have = 0
    for code, name, best in rows:
        if best:
            have += 1
            sc, book, vol, page, nm = best[0]
            lines.append("| %s | %s | %s %s册 p%s %s | %.0f |"
                         % (code, name, book, vol or "-", page, nm[:20], sc))
        else:
            lines.append("| %s | %s | —（无 ≥70 近似） | — |" % (code, name))
    lines += ["", f"**结论：{have} / {len(rows)} 条在原始库里有近似条目（≥70），其余确属缺源。**"]
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    print("缺口 %d｜有近似 %d" % (len(rows), have))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
