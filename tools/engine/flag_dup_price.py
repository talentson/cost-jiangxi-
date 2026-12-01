# -*- coding: utf-8 -*-
"""把「同名异价」标记进统一索引，供组价时提示用哪一册。"""
from __future__ import annotations

import collections
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")


def main(tol: float = 0.01) -> int:
    con = sqlite3.connect(DB)
    cols = [r[1] for r in con.execute("PRAGMA table_info(quota_index_merged)")]
    if "同名异价" not in cols:
        con.execute("ALTER TABLE quota_index_merged ADD COLUMN 同名异价 INT DEFAULT 0")
    if "基价" not in cols:
        con.execute("ALTER TABLE quota_index_merged ADD COLUMN 基价 REAL")
    # 回填基价
    con.execute("""
        UPDATE quota_index_merged SET 基价 = (
            SELECT MAX(f.基价) FROM quota_consum_full f
            WHERE f.子目编号 = quota_index_merged.编号 AND f.册 = quota_index_merged.册)
        WHERE 来源='广联达导出'
    """)
    # 找同名异价
    rows = con.execute("SELECT 子目编号, 子目名称, 册, 基价 FROM quota_consum_full "
                       "WHERE ifnull(基价,0)>0").fetchall()
    by = collections.defaultdict(lambda: collections.defaultdict(float))
    for code, name, book, base in rows:
        key = (code, name)
        by[key][book] = max(by[key][book], base)
    flagged = 0
    for (code, name), books in by.items():
        if len(books) < 2:
            continue
        vals = list(books.values())
        if max(vals) - min(vals) <= tol * max(max(vals), 1):
            continue
        for book in books:
            con.execute("UPDATE quota_index_merged SET 同名异价=1 WHERE 册=? AND 编号=?",
                        (book, code))
        flagged += 1
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM quota_index_merged WHERE 同名异价=1").fetchone()[0]
    con.close()
    print("标记同名异价 %d 组，涉及索引行 %d 条" % (flagged, n))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
