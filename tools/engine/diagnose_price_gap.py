# -*- coding: utf-8 -*-
"""定性「Σ消耗量 ≠ 基价」的原因：机械缺失 / 单价缺失 / 口径差异。

输出 docs/reference/基价差额定性.md
"""
from __future__ import annotations

import datetime
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
OUT = r"D:/dsh/计价软件/docs/reference/基价差额定性.md"


def main() -> int:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    bad = con.execute("SELECT * FROM quota_consum_check WHERE 状态='不闭合'").fetchall()
    kinds = {"机械缺失": 0, "单价缺失": 0, "口径差异": 0}
    samples = []
    for r in bad:
        lib, code = r["库"], r["编号"]
        q = con.execute("SELECT 基价,机械费 FROM quota WHERE 库=? AND 编号=?",
                        (lib, code)).fetchone()
        mech_fee = float(q["机械费"] or 0) if q else 0.0
        rows = con.execute(
            "SELECT COUNT(*) n, SUM(CASE WHEN ifnull(单价,0)=0 THEN 1 ELSE 0 END) zero, "
            "SUM(CASE WHEN 名称 LIKE '%台班%' OR 名称 LIKE '%机械%' OR 名称 LIKE '%机%' "
            "THEN 1 ELSE 0 END) mech "
            "FROM consumption WHERE 库=? AND 定额编号=?", (lib, code)).fetchone()
        zero = rows["zero"] or 0
        mech = rows["mech"] or 0
        if mech_fee > 0 and mech == 0:
            kind = "机械缺失"
        elif zero > 0:
            kind = "单价缺失"
        else:
            kind = "口径差异"
        kinds[kind] += 1
        if len(samples) < 12:
            samples.append((lib, code, r["基价"], r["合价合计"], r["差额"], kind))
    total = len(bad)
    lines = ["# 基价差额定性（Σ消耗量 ≠ 基价）", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             f"- 不闭合总数：**{total}**", "",
             "| 原因 | 条数 | 占比 |", "|---|---|---|"]
    for k, v in kinds.items():
        lines.append("| %s | %d | %.1f%% |" % (k, v, 100.0 * v / max(total, 1)))
    lines += ["", "## 样例", "", "| 库 | 编号 | 基价 | Σ明细 | 差额 | 判定 |", "|---|---|---|---|---|---|"]
    for s in samples:
        lines.append("| %s | %s | %.2f | %.2f | %.2f | %s |" % s)
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    print("不闭合 %d：%s" % (total, kinds))
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
