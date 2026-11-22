# -*- coding: utf-8 -*-
"""按真实工程统计组价方案覆盖：多少清单有方案、多少有可计价方案。

产出 docs/reference/工程组价覆盖.md
"""
from __future__ import annotations

import datetime
import glob
import os
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")

from tools.engine.plan_price import plans_for  # noqa: E402

OUT = r"D:/dsh/计价软件/docs/reference/工程组价覆盖.md"
ROOT = r"D:/dsh/计价软件/out"


def main() -> int:
    rows = []
    for db in sorted(glob.glob(os.path.join(ROOT, "*", "project.db"))):
        pid = os.path.basename(os.path.dirname(db))
        if pid.startswith("_") or "trash" in pid:
            continue
        is_demo = any(k in pid.lower() for k in ("demo", "test", "imp_"))
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            bills = con.execute("SELECT code, name FROM boq_item").fetchall()
            con.close()
        except Exception:
            continue
        if not bills:
            continue
        with_plan = with_price = 0
        for code, name in bills:
            ps = plans_for(code, limit_sources=3)
            if ps:
                with_plan += 1
                if any(p.cost > 0 for p in ps):
                    with_price += 1
        rows.append((pid, len(bills), with_plan, with_price, is_demo))
    rows.sort(key=lambda r: (r[4], -r[1]))
    lines = ["# 真实工程组价覆盖（按工程统计）", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             "- 口径：清单有历史套法=有方案；方案直接费>0=可计价", "",
             "| 工程 | 清单数 | 有方案 | 有可计价方案 |", "|---|---|---|---|"]
    tp = twp = tb = 0
    for pid, n, wp, wpr, is_demo in rows[:40]:
        lines.append("| %s | %d | %d（%.0f%%） | %d（%.0f%%） |"
                     % (pid[:28], n, wp, 100.0 * wp / n, wpr, 100.0 * wpr / n))
        tb += n
        tp += wp
        twp += wpr
    # GBQ 80 本真实工程的清单（gbq_project_boq）覆盖
    gb_lines = []
    try:
        con = sqlite3.connect(f"file:{os.path.join(ROOT, 'sjms_quota.sqlite')}?mode=ro", uri=True)
        codes = [r[0] for r in con.execute(
            "SELECT DISTINCT 清单编码 FROM gbq_project_boq "
            "WHERE trim(ifnull(清单编码,''))<>''")]
        con.close()
        from tools.engine.quota_suggest import suggest
        wp = ws = wsp = 0
        for c in codes:
            if plans_for(c, limit_sources=1):
                wp += 1
                continue
            r = suggest(c, "", k=1)
            if r:
                ws += 1
                if r[0].base and r[0].base > 0:
                    wsp += 1
        n = max(len(codes), 1)
        gb_lines = ["", "## GBQ 80 本真实工程清单覆盖", "",
                    f"- 清单编码去重：{len(codes)}",
                    f"- 有历史套法：**{wp}（{100.0 * wp / n:.1f}%）**",
                    f"- 无历史但有推荐：**{ws}（{100.0 * ws / n:.1f}%）**，其中可计价 {wsp}",
                    f"- **合计可用（历史+推荐）：{wp + ws}（{100.0 * (wp + ws) / n:.1f}%）**"]
    except Exception as exc:
        gb_lines = ["", f"（GBQ 覆盖统计失败：{exc}）"]
    real = [r for r in rows if not r[4]]
    rb = sum(r[1] for r in real)
    rp = sum(r[2] for r in real)
    rwp = sum(r[3] for r in real)
    lines += ["", "## 分口径合计", "",
              "| 口径 | 工程 | 清单 | 有方案 | 可计价 |",
              "|---|---|---|---|---|",
              "| 真实工程（不含 demo/test/导入测试） | %d | %d | %d（%.1f%%） | %d（%.1f%%） |"
              % (len(real), rb, rp, 100.0 * rp / max(rb, 1), rwp, 100.0 * rwp / max(rb, 1)),
              "| 全部（前 40 个工程） | %d | %d | %d（%.1f%%） | %d（%.1f%%） |"
              % (len(rows), tb, tp, 100.0 * tp / max(tb, 1), twp, 100.0 * twp / max(tb, 1))]
    lines += gb_lines
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    print("工程 %d｜清单 %d｜有方案 %d｜可计价 %d" % (len(rows), tb, tp, twp))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
