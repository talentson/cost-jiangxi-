# -*- coding: utf-8 -*-
"""建统一定额索引：合并广联达导出与神机妙算老库的编号，标注来源与是否可组价。

用途：让 load_norm_any 一次命中（避免每次回退查 20 万行消耗量表）。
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
    con.execute("DROP TABLE IF EXISTS quota_index_merged")
    # 同编号在不同册里可能是不同子目（如 3-3-23 在房建与市政各有一说），故以「册+编号」为键
    con.execute("""CREATE TABLE quota_index_merged(
        册 TEXT, 编号 TEXT, 名称 TEXT, 单位 TEXT, 来源 TEXT, 有消耗量 INT,
        PRIMARY KEY (册, 编号))""")
    # 广联达导出
    con.execute("""
        INSERT OR REPLACE INTO quota_index_merged
        SELECT 册, 子目编号, MIN(子目名称), MIN(子目单位), '广联达导出', 1
        FROM quota_consum_full GROUP BY 册, 子目编号
    """)
    n1 = con.total_changes
    # 老库（只补广联达没有的）
    con.execute("""
        INSERT OR IGNORE INTO quota_index_merged
        SELECT '老库:' || ifnull(q.库,''), q.编号, q.名称, ifnull(q.单位,''), '老库',
               CASE WHEN EXISTS(SELECT 1 FROM consumption c WHERE c.定额编号=q.编号) THEN 1 ELSE 0 END
        FROM quota q GROUP BY q.库, q.编号
    """)
    con.commit()
    tot = con.execute("SELECT COUNT(*) FROM quota_index_merged").fetchone()[0]
    by = con.execute("SELECT 来源, COUNT(*), SUM(有消耗量) FROM quota_index_merged GROUP BY 来源").fetchall()
    dup = con.execute("SELECT COUNT(*) FROM (SELECT 编号 FROM quota_index_merged "
                      "GROUP BY 编号 HAVING COUNT(*)>1)").fetchone()[0]
    con.execute("CREATE INDEX IF NOT EXISTS idx_qi_code ON quota_index_merged(编号)")
    # 给回退查询加索引
    try:
        con.execute("CREATE INDEX IF NOT EXISTS idx_cons_code ON consumption(定额编号)")
    except sqlite3.OperationalError:
        pass
    try:
        con.execute("CREATE INDEX IF NOT EXISTS idx_qf_code ON quota_consum_full(子目编号)")
    except sqlite3.OperationalError:
        pass
    con.commit()
    con.close()
    print("统一索引 quota_index_merged：%d 条" % tot)
    for src, n, ok in by:
        print("   %-10s %6d 条（有消耗量 %d）" % (src, n, ok or 0))
    print("跨册重号 %d 个（已按「册+编号」区分，避免张冠李戴）" % dup)
    print("已建索引：consumption(定额编号)、quota_consum_full(子目编号)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
