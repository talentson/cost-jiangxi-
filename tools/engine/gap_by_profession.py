# -*- coding: utf-8 -*-
"""组价缺口按专业聚类：哪些真实清单既无历史套法、也无推荐。

产出 docs/reference/组价缺口_按专业.md
"""
from __future__ import annotations

import collections
import datetime
import os
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")

from tools.engine.plan_price import plans_for      # noqa: E402
from tools.engine.quota_suggest import suggest    # noqa: E402

DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
OUT = r"D:/dsh/计价软件/docs/reference/组价缺口_按专业.md"
PROF = {"01": "房建", "02": "装饰", "03": "安装", "04": "市政", "05": "园林"}


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute(
        "SELECT DISTINCT 清单编码, 名称, 工程名 FROM gbq_project_boq "
        "WHERE trim(ifnull(清单编码,''))<>''").fetchall()
    con.close()
    gaps, unpriced = [], []
    for code, name, proj in rows:
        if str(code).startswith("0413"):        # 措施项目单列
            continue
        if plans_for(code, limit_sources=1):
            continue
        cand = suggest(code, name or "", k=3)
        if any((x.score >= 50 and x.base and x.base > 0) for x in cand):
            continue
        if any(x.score >= 50 for x in cand):
            unpriced.append((code, name or "", proj or ""))
            continue
        gaps.append((code, name or "", proj or ""))
    by_prof = collections.Counter(g[:2] for g, _, _ in [(g[0], g[1], g[2]) for g in gaps])
    prof_cnt = collections.Counter(c[:2] for c, _, _ in gaps)
    samples = collections.defaultdict(list)
    for code, name, proj in gaps:
        p = code[:2]
        if len(samples[p]) < 12:
            samples[p].append((code, name, proj))

    lines = ["# 组价缺口（按专业聚类）", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             f"- 口径：GBQ 真实工程清单中，**既无历史套法、也无推荐候选**的条目",
             f"- 无方案：**{len(gaps)}** 条；有方案但缺基价：**{len(unpriced)}** 条", "",
             "| 专业 | 缺口 | 占本专业清单 | 说明 |", "|---|---|---|---|"]
    total_by_prof = collections.Counter(c[:2] for c, _, _ in rows)
    for p, n in prof_cnt.most_common():
        lines.append("| %s（%s） | %d | %.0f%% | %s |"
                     % (p, PROF.get(p, "?"), n, 100.0 * n / max(total_by_prof[p], 1),
                        "缺定额书/库" if p in ("03", "04", "05") else "名称差异/非常见子目"))
    for p, items in samples.items():
        lines += ["", f"## {p} {PROF.get(p, '')} 缺口样例", "", "| 清单编码 | 名称 | 工程 |", "|---|---|---|"]
        for code, name, proj in items:
            lines.append("| %s | %s | %s |" % (code, name[:20], proj[:16]))
    lines += ["", "## 有方案但缺基价（按专业）", ""]
    upc = collections.Counter(c[:2] for c, _, _ in unpriced)
    lines += ["| 专业 | 条数 |", "|---|---|"]
    for p, n in upc.most_common():
        lines.append("| %s（%s） | %d |" % (p, PROF.get(p, "?"), n))
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    print("缺口 %d 条：%s；缺价 %d 条" % (len(gaps), dict(prof_cnt), len(unpriced)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
