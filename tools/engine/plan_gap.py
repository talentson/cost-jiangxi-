# -*- coding: utf-8 -*-
"""组价缺口清单：按章列出「标准清单编码里没有历史套法」的项，指导补书/补数据。"""
from __future__ import annotations

import datetime
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    # 直接执行脚本时仅补当前包根；不写开发机绝对路径。
    sys.path.insert(0, str(ROOT))

from tools.engine.plan_price import plans_for_codes  # noqa: E402
from tools.engine.quota_db import open_quota_ro, quota_db_path  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
DB = str(ROOT / "out" / "sjms_quota.sqlite")
_DEFAULT_DB = DB
OUT = str(ROOT / "docs" / "reference" / "组价缺口清单.md")


def main() -> int:
    db = None if DB == _DEFAULT_DB else DB
    con = open_quota_ro(quota_db_path(db))
    codes = [r[0] for r in con.execute(
        'SELECT DISTINCT "项目编码" FROM std13_bill WHERE "项目编码" LIKE "01%"')]
    names = {r[0]: r[1] for r in con.execute('SELECT "项目编码","项目名称" FROM std13_bill')}
    con.close()
    by_ch: dict[str, list[str]] = {}
    plans_by_code = plans_for_codes(codes, db=db, limit_sources=1)
    for c in sorted(codes):
        if plans_by_code[c]:
            continue
        by_ch.setdefault(c[:4], []).append(c)
    lines = ["# 组价缺口清单（标准编码里没有历史套法的项）", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             f"- 口径：std13_bill 中 01* 编码，`plans_for()` 无方案的即缺口", ""]
    total = sum(len(v) for v in by_ch.values())
    lines.append(f"缺口合计 **{total}** 条，涉及 **{len(by_ch)}** 章。")
    for ch in sorted(by_ch):
        lines += ["", f"## 第 {ch} 章（缺口 {len(by_ch[ch])} 条）", "",
                  "| 编码 | 名称 |", "|---|---|"]
        for c in by_ch[ch][:30]:
            lines.append("| %s | %s |" % (c, (names.get(c) or "")[:28]))
        if len(by_ch[ch]) > 30:
            lines.append("| … | 其余 %d 条 |" % (len(by_ch[ch]) - 30))
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT, "｜缺口", total, "条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
