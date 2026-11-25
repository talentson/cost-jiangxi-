# -*- coding: utf-8 -*-
"""缺口翻书核对工作单：每条缺口给出应查的册/页与最接近的原始条目。

产出 docs/reference/翻书核对工作单.md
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
OUT = r"D:/dsh/计价软件/docs/reference/翻书核对工作单.md"
FEE = ("安全文明施工", "临时设施", "夜间施工", "二次搬运", "冬雨季", "已完工程保护",
       "赶工", "检验试验", "工程定位", "特殊地区")
REAL = ("签证", "暂估", "认价", "索赔", "零星")
BOOK_HINT = {"01": "房建与装饰(2017)", "02": "房建与装饰(2017)", "03": "通用安装(2017)",
             "04": "市政(2017)", "05": "园林绿化(2023)", "08": "通用安装(2017)"}


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    bills = con.execute(
        "SELECT DISTINCT 清单编码, 名称 FROM gbq_project_boq WHERE trim(ifnull(清单编码,''))<>''"
    ).fetchall()
    pool = con.execute("SELECT 书,册,页,名称 FROM quota_book_ocr").fetchall()
    con.close()

    gaps = []
    for code, name in bills:
        cs, ns = str(code), (name or "")
        if cs.startswith("0413") or any(w in ns for w in FEE) or any(w in ns for w in REAL) or "B" in cs:
            continue
        if plans_for(code, limit_sources=1):
            continue
        if any(x.score >= 50 for x in suggest(code, ns, k=3)):
            continue
        best = []
        for book, vol, page, nm in pool:
            sc = fuzz.token_set_ratio(ns, nm or "")
            if sc >= 50:
                best.append((sc, book, vol, page, nm))
        best.sort(reverse=True)
        gaps.append((cs, ns, BOOK_HINT.get(cs[:2], "—"), best[:5]))

    lines = ["# 缺口翻书核对工作单", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             f"- 缺口：**{len(gaps)}** 条（不含措施费/签证/0413）",
             "- 用法：按「建议查」到对应册页翻书；若书里有 → 补录；若确实没有 → 结论记「无对应子目」", ""]
    for code, name, book, best in gaps:
        lines += ["## %s %s" % (code, name[:24]), "",
                  "- 建议查：**%s**" % book]
        if best:
            lines.append("- 原始库最接近（相似度/书/册/页/名称）：")
            for sc, b, v, p, nm in best:
                lines.append("  - %.0f%%｜%s %s册 p%s｜%s" % (sc, b, v or "-", p, nm[:26]))
        else:
            lines.append("- 原始库无 ≥50 相似条目 → 极可能「书里没有」")
        lines.append("")
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    print("缺口 %d 条" % len(gaps))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
