# -*- coding: utf-8 -*-
"""消耗量与定额计价（基价）完整性/一致性审计。

产出：
- 表 `quota_consum_check`：每个定额的 明细条数 / 合价合计 / 基价 / 差额 / 状态
- 报告 `docs/reference/消耗量与基价审计.md`

状态口径：
    完整     明细 ≥1 且 |Σ合价 − 基价| ≤ 0.01
    1%内     相对差 ≤1%
    不闭合   相对差 >1%
    缺明细   无任何消耗量行
"""
from __future__ import annotations

import datetime
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
OUT = r"D:/dsh/计价软件/docs/reference/消耗量与基价审计.md"


def main() -> int:
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS quota_consum_check(
        库 TEXT, 编号 TEXT, 明细条数 INTEGER, 合价合计 REAL, 基价 REAL, 差额 REAL, 状态 TEXT)""")
    con.execute("DELETE FROM quota_consum_check")
    con.execute("""
        INSERT INTO quota_consum_check(库,编号,明细条数,合价合计,基价,差额,状态)
        SELECT q.库, q.编号,
               ifnull(s.n,0), ifnull(s.t,0), ifnull(q.基价,0),
               ifnull(s.t,0)-ifnull(q.基价,0),
               CASE
                 WHEN ifnull(s.n,0)=0 THEN '缺明细'
                 WHEN abs(ifnull(s.t,0)-ifnull(q.基价,0))<=0.01 THEN '完整'
                 WHEN ifnull(q.基价,0)>0 AND abs(ifnull(s.t,0)-ifnull(q.基价,0))<=ifnull(q.基价,0)*0.01 THEN '1%内'
                 ELSE '不闭合'
               END
        FROM quota q LEFT JOIN (
            SELECT 库, 定额编号, COUNT(*) n, SUM(合价) t FROM consumption GROUP BY 库, 定额编号
        ) s ON s.库=q.库 AND s.定额编号=q.编号
    """)
    con.commit()
    rows = con.execute("""
        SELECT 库, COUNT(*) 总数,
               SUM(状态='完整') 完整, SUM(状态='1%内') 一内,
               SUM(状态='不闭合') 不闭, SUM(状态='缺明细') 缺明细
        FROM quota_consum_check GROUP BY 库 ORDER BY 总数 DESC""").fetchall()
    lines = ["# 消耗量与定额计价（基价）审计", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             "- 口径：Σ明细合价 vs 定额基价；明细条数为 0 → 缺明细", "",
             "| 库 | 定额数 | 完整 | 1%内 | 不闭合 | 缺明细 | 明细覆盖率 |",
             "|---|---|---|---|---|---|---|"]
    for lib, n, ok, w1, bad, miss in rows:
        lines.append("| %s | %d | %d | %d | %d | %d | %.1f%% |"
                     % (lib, n, ok or 0, w1 or 0, bad or 0, miss or 0,
                        100.0 * (n - (miss or 0)) / max(n, 1)))
    lines += ["", "## 不闭合样例（差额最大）", "",
              "| 库 | 编号 | 明细 | Σ合价 | 基价 | 差额 |", "|---|---|---|---|---|---|"]
    for lib, code, cnt, total, base, diff in con.execute(
            "SELECT 库,编号,明细条数,合价合计,基价,差额 FROM quota_consum_check "
            "WHERE 状态='不闭合' ORDER BY ABS(差额) DESC LIMIT 12"):
        lines.append("| %s | %s | %d | %.2f | %.2f | %.2f |" % (lib, code, cnt, total, base, diff))
    zero_price = con.execute("SELECT COUNT(*) FROM consumption WHERE 单价 IS NULL OR 单价=0").fetchone()[0]
    lines += ["", "## 人材机单价缺失", "",
              f"明细行中单价为空或 0：**{zero_price}** 行（占全部 {con.execute('SELECT COUNT(*) FROM consumption').fetchone()[0]} 行的 "
              f"{100.0 * zero_price / max(con.execute('SELECT COUNT(*) FROM consumption').fetchone()[0], 1):.1f}%）。",
              "这类行会导致 Σ合价 偏低，不闭合往往由此产生。"]
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    for r in rows:
        print("  %s 完整%d 1%%内%d 不闭合%d 缺明细%d" % (r[0], r[2] or 0, r[3] or 0, r[4] or 0, r[5] or 0))
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
