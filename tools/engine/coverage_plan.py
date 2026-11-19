# -*- coding: utf-8 -*-
"""真实工程「可组价率」与「可比清单率」统计。

- 可组价：参考库里有同码历史套法（plans_for 非空）
- 可比清单：无套法但能检索到相似历史清单（similar_bills 命中）
"""
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
from tools.engine.bill_similar import similar_bills  # noqa: E402
from tools.engine.plan_price import plans_for  # noqa: E402

PROJ = sys.argv[1] if len(sys.argv) > 1 else r"D:/dsh/计价软件/out/proj2017_demo/project.db"


def main() -> int:
    con = sqlite3.connect(f"file:{PROJ}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT code, name, qty, feature FROM boq_item ORDER BY id").fetchall()
    con.close()
    have = multi = simi = none = 0
    for r in rows:
        plans = plans_for(r["code"])
        if plans:
            have += 1
            if len(plans) >= 2:
                multi += 1
            continue
        if similar_bills(r["code"], r["name"] or "", r["feature"] or "", k=1):
            simi += 1
        else:
            none += 1
    total = len(rows)
    print(f"清单 {total} 条：有历史套法 {have}（{have/total:.1%}）｜≥2 套法 {multi}｜"
          f"无套法但有相似清单 {simi}（{simi/total:.1%}）｜无任何参考 {none}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
