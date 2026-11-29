# -*- coding: utf-8 -*-
"""组装 2017/2023 定额全量条目：三费（文本层直取）× OCR 名称/单位。

产物表 quota_2017_full(书,册,页,编号,名称,单位,基价,人工费,材料费,机械费,来源)
用途：2017 取费基数（定额人工费/机械费）、推荐候选、三费查询。
"""
from __future__ import annotations

import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")


def main() -> int:
    con = sqlite3.connect(DB)
    try:
        con.execute("DROP TABLE IF EXISTS quota_2017_full")
        con.execute("""CREATE TABLE quota_2017_full(
            书 TEXT, 册 TEXT, 页 INT, 编号 TEXT, 名称 TEXT, 单位 TEXT,
            基价 REAL, 人工费 REAL, 材料费 REAL, 机械费 REAL, 来源 TEXT)""")
        con.execute("""
            INSERT INTO quota_2017_full(书,册,页,编号,名称,单位,基价,人工费,材料费,机械费,来源)
            SELECT f.书, f.册, f.页, f.编号, MIN(o.名称), MIN(o.单位),
                   f.基价, f.人工费, f.材料费, f.机械费,
                   'PDF文本层直取 + OCR名称(同页同编号)'
            FROM quota_book_fee f
            JOIN quota_book_ocr o
              ON o.编号 = f.编号 AND o.页 = f.页 AND o.书 = f.书
            WHERE f.状态 = 'OK' AND trim(ifnull(o.名称,'')) <> ''
            GROUP BY f.书, f.册, f.页, f.编号, f.基价, f.人工费, f.材料费, f.机械费
        """)
        con.commit()
        n = con.execute("SELECT COUNT(*) FROM quota_2017_full").fetchone()[0]
        labor = con.execute("SELECT COUNT(*) FROM quota_2017_full WHERE 人工费>0").fetchone()[0]
        by_book = con.execute(
            "SELECT 书, COUNT(*) FROM quota_2017_full GROUP BY 书 ORDER BY 2 DESC").fetchall()
    finally:
        con.close()
    print("quota_2017_full %d 条，有人工费 %d（%.1f%%）" % (n, labor, 100.0 * labor / max(n, 1)))
    for b, c in by_book:
        print("  %-8s %d" % (b, c))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
