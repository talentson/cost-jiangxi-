# -*- coding: utf-8 -*-
"""对组价缺口逐条定性：库里有但被门禁拦 / 库里类似但名称差 / 库里确实没有。

产出 docs/reference/组价缺口定性.md
"""
from __future__ import annotations

import collections
import datetime
import re
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")

from tools.engine.plan_price import plans_for  # noqa: E402
from tools.engine.quota_suggest import suggest  # noqa: E402

DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
OUT = r"D:/dsh/计价软件/docs/reference/组价缺口定性.md"
CORE = re.compile(r"[\u4e00-\u9fff]{2,}")


def core_words(name: str) -> list[str]:
    """取名称里的实义片段（去括号内容后按标点切）。"""
    t = re.sub(r"[（(].*?[)）]", "", name or "")
    parts = [p for p in re.split(r"[,，、;；\s]+", t) if len(p) >= 2]
    return [p for p in parts if CORE.search(p)]


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    bills = con.execute(
        "SELECT DISTINCT 清单编码, 名称 FROM gbq_project_boq WHERE trim(ifnull(清单编码,''))<>''"
    ).fetchall()
    prod_names = [r[0] for r in con.execute("SELECT 名称 FROM quota_book")]
    cand_names = [r[0] for r in con.execute("SELECT 名称 FROM quota_book_cand LIMIT 40000")]
    kinds = collections.Counter()
    rows_out = []
    for code, name in bills:
        if plans_for(code, limit_sources=1):
            continue
        cand = suggest(code, name or "", k=3)
        if any(c.score >= 50 for c in cand):
            continue
        words = core_words(name or "")
        hit_prod = [w for w in words if any(w in pn for pn in prod_names)]
        hit_cand = [w for w in words if any(w in cn for cn in cand_names)]
        if hit_prod:
            kind = "生产层有类似（名称需同义词）"
        elif hit_cand:
            kind = "候选层有（待核对）"
        else:
            kind = "库内确实没有（需补书/补库）"
        kinds[kind] += 1
        if len(rows_out) < 60:
            rows_out.append((code, (name or "")[:18], kind, "、".join(hit_prod[:2]) or "、".join(hit_cand[:2])))
    con.close()
    lines = ["# 组价缺口定性", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             f"- 缺口合计：{sum(kinds.values())}", "",
             "| 定性 | 条数 |", "|---|---|"]
    for k, v in kinds.most_common():
        lines.append("| %s | %d |" % (k, v))
    lines += ["", "## 逐条", "", "| 清单编码 | 名称 | 定性 | 命中的库内词 |", "|---|---|---|---|"]
    for r in rows_out:
        lines.append("| %s | %s | %s | %s |" % r)
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    print(dict(kinds))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
