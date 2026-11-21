# -*- coding: utf-8 -*-
"""市政（04*）定额推荐覆盖率：用 OCR 出的定额书条目评估，产出 Markdown。"""
from __future__ import annotations

import datetime
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")

from tools.engine.quota_suggest import suggest  # noqa: E402

DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
OUT = r"D:/dsh/计价软件/docs/reference/市政定额OCR覆盖.md"


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute('SELECT "项目编码","项目名称","计量单位" FROM std13_bill '
                       'WHERE "项目编码" LIKE "04%"').fetchall()
    ocr = con.execute("SELECT COUNT(*) FROM quota_book_ocr").fetchone()[0]
    con.close()
    sample = rows[:120]
    stat = {"≥60": 0, "40-60": 0, "<40": 0}
    samples = []
    for code, name, unit in sample:
        r = suggest(code, name or "", k=1, unit_hint=unit or "")
        sc = r[0].score if r else 0
        key = "≥60" if sc >= 60 else ("40-60" if sc >= 40 else "<40")
        stat[key] += 1
        if len(samples) < 8:
            samples.append((code, name, r[0].quota if r else "", r[0].name[:20] if r else "", sc))
    n = len(sample)
    good = stat["≥60"] + stat["40-60"]
    lines = ["# 市政定额 OCR 覆盖（自动生成）", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             f"- 定额书 OCR 条目：**{ocr}**",
             f"- 抽样：std13_bill 中 04* 编码前 {n} 条", "",
             "| 匹配度 | 条数 | 占比 |", "|---|---|---|"]
    for k in ("≥60", "40-60", "<40"):
        lines.append("| %s | %d | %.1f%% |" % (k, stat[k], 100.0 * stat[k] / max(n, 1)))
    lines += ["", f"**≥40 合计：{good}/{n} = {good/max(n,1):.1%}**", "",
              "## 抽样明细", "", "| 清单 | 名称 | 推荐定额 | 定额名称 | 分 |", "|---|---|---|---|---|"]
    for code, name, q, qn, sc in samples:
        lines.append("| %s | %s | %s | %s | %.1f |" % (code, (name or "")[:14], q, qn, sc))
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    print("OCR %d｜抽样 %d｜≥40 %d (%.1f%%)" % (ocr, n, good, 100.0 * good / max(n, 1)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
