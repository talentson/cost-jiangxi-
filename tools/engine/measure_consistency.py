# -*- coding: utf-8 -*-
"""措施金额一致性核对：measure_item 合计 vs 取费结果（fee_result）中的措施金额。

产出 docs/reference/措施一致性核对.md
"""
from __future__ import annotations

import datetime
import glob
import json
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = r"D:/dsh/计价软件/out"
OUT = r"D:/dsh/计价软件/docs/reference/措施一致性核对.md"


def latest_fee(con) -> dict | None:
    try:
        row = con.execute("SELECT payload FROM fee_result ORDER BY id DESC LIMIT 1").fetchone()
    except sqlite3.OperationalError:
        return None
    if not row:
        return None
    try:
        return json.loads(row[0])
    except Exception:
        return None


def main() -> int:
    rows = []
    for db in sorted(glob.glob(os.path.join(ROOT, "*", "project.db"))):
        pid = os.path.basename(os.path.dirname(db))
        if pid.startswith("_") or "gatetest" in pid:
            continue
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            m_total = 0.0
            try:
                m_total = con.execute("SELECT ifnull(SUM(amount),0) FROM measure_item").fetchone()[0] or 0
            except sqlite3.OperationalError:
                pass
            unit = 0.0
            try:
                unit = con.execute(
                    "SELECT ifnull(SUM(ifnull(ref_amount,0)),0) FROM boq_item "
                    "WHERE substr(code,1,4) IN ('0411','0413')").fetchone()[0] or 0
            except sqlite3.OperationalError:
                pass
            fee = latest_fee(con) or {}
            f = fee.get("fee") or {}
            f_measure = float(f.get("措施") or 0)
            unpriced = fee.get("unpriced")
            if unpriced is None:
                try:
                    unpriced = con.execute(
                        "SELECT COUNT(*) FROM boq_item WHERE ifnull(ref_amount,0)=0").fetchone()[0]
                except sqlite3.OperationalError:
                    unpriced = 0
        finally:
            con.close()
        if not (m_total or unit or f_measure):
            continue
        mine = float(m_total) + float(unit)
        diff = round(mine - f_measure, 2)
        rows.append((pid, round(float(m_total), 2), round(float(unit), 2), round(mine, 2),
                     round(f_measure, 2), diff, int(unpriced or 0)))
    lines = ["# 措施金额一致性核对", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             "- 口径：本系统措施合计（总价措施 measure_item + 单价措施 0411/0413 清单）"
             " vs 取费结果 fee_result 的措施金额", "",
             "| 工程 | 总价措施 | 单价措施 | 本系统合计 | 取费结果措施 | 差额 | 未组价 | 判定 |",
             "|---|---|---|---|---|---|---|---|"]
    bad = 0
    for pid, m, u, mine, fm, diff, unpriced in rows:
        if abs(diff) <= 0.01:
            verdict = "一致"
        elif fm == 0:
            verdict = "取费未计"
        elif unpriced > 0:
            verdict = "口径不同源（取费仅含已组价，未组价 %d 条）" % unpriced
        else:
            verdict = "不一致，需核查"
        bad += 0 if verdict == "一致" else 1
        lines.append("| %s | %.2f | %.2f | %.2f | %.2f | %.2f | %d | %s |"
                     % (pid[:26], m, u, mine, fm, diff, unpriced, verdict))
    lines += ["", f"**工程 {len(rows)} 个，一致 {len(rows)-bad} 个，需处理 {bad} 个。**",
              "", "> 「取费未计」多见于尚未跑取费或源件无措施行的工程；「不一致」需回口径表核查。"]
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT, "工程", len(rows), "需处理", bad)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
