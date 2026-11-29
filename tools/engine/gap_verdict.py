# -*- coding: utf-8 -*-
"""缺口定论表：按关键词回 2017/2023 书 OCR 找证据页，给出「书里有/疑似缺/需人工」判定。

产出 docs/reference/缺口定论表.md
"""
from __future__ import annotations

import datetime
import os
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")

from tools.engine.plan_price import plans_for          # noqa: E402
from tools.engine.quota_suggest import suggest         # noqa: E402

DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
OUT = r"D:/dsh/计价软件/docs/reference/缺口定论表.md"
FEE = ("安全文明施工", "临时设施", "夜间施工", "二次搬运", "冬雨季", "已完工程保护",
       "赶工", "检验试验", "工程定位", "特殊地区")
REAL = ("签证", "暂估", "认价", "索赔", "零星")
BOOK = {"01": "房建", "02": "房建", "03": "安装", "04": "市政", "05": "园林"}


def keywords(name: str) -> list[str]:
    """从清单名取 2~3 个关键词（去掉括号内容与常见修饰）。"""
    import re
    t = re.sub(r"[（(].*?[)）]", "", name or "")
    parts = [p for p in re.split(r"[,，、;；\s]+", t) if len(p) >= 2]
    if not parts:
        return [t[:3]] if t else []
    out = [parts[0][:4]]
    if len(parts) > 1:
        out.append(parts[1][:4])
    return out


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    bills = con.execute(
        "SELECT DISTINCT 清单编码, 名称 FROM gbq_project_boq WHERE trim(ifnull(清单编码,''))<>''"
    ).fetchall()
    rows = []
    for code, name in bills:
        cs, ns = str(code), (name or "")
        if cs.startswith(("0413", "0411")) or any(w in ns for w in FEE) or any(w in ns for w in REAL) or "B" in cs:
            continue
        if plans_for(code, limit_sources=1):
            continue
        if any(x.score >= 50 for x in suggest(code, ns, k=3)):
            continue
        book = BOOK.get(cs[:2], "")
        hits = []
        for kw in keywords(ns):
            for r in con.execute(
                    "SELECT 书, 册, 页, 名称 FROM quota_book_ocr WHERE 书=? AND 名称 LIKE ? LIMIT 2",
                    (book, "%" + kw + "%")):
                hits.append((kw, r[1] or "-", r[2], r[3][:20]))
        verdict = "书里有（需人工确认能否套用）" if hits else "疑似书里没有（或 OCR 漏页）"
        rows.append((cs, ns[:20], book or "—", verdict, hits[:2]))
    con.close()
    lines = ["# 缺口定论表", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             f"- 缺口：**{len(rows)}** 条（不含措施费/签证/0413）", "",
             "| 清单编码 | 名称 | 应查书 | 判定 | 证据（册/页/原文） |",
             "|---|---|---|---|---|"]
    for cs, ns, book, verdict, hits in rows:
        ev = "；".join("%s册 p%s %s" % (h[1], h[2], h[3]) for h in hits) or "—"
        lines.append("| %s | %s | %s | %s | %s |" % (cs, ns, book, verdict, ev))
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT, "缺口", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
