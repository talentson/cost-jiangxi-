# -*- coding: utf-8 -*-
"""按「书↔库+同号+同名」重算 quota_2017_full.来源（T-20261201-001）。

- 改前备份整库到 out/qa/backup_sjms_quota_pre_2017source_<时间戳>.sqlite
- 改前/改后各打一次来源分布
- 幂等：第二遍 changed=0

口径与 import_glodon_2017.py 的写入条件一致（名称长度 ≥4）；
3 字同名「天沟板」不计入，故 14,212 而非 14,213。
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))  # repo root

from tools.engine.quota_2017_source import recompute  # noqa: E402

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
QA = os.path.join(ROOT, "qa")


def distribution(con) -> list[tuple[str, int]]:
    return con.execute(
        "SELECT 来源, COUNT(*) FROM quota_2017_full GROUP BY 来源 ORDER BY 2 DESC").fetchall()


def main() -> int:
    if not os.path.isfile(DB):
        print("缺库：%s" % DB)
        return 2
    os.makedirs(QA, exist_ok=True)
    backup = os.path.join(QA, "backup_sjms_quota_pre_2017source_%s.sqlite"
                          % time.strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(DB, backup)
    print("备份：%s（%.1f MB）" % (backup, os.path.getsize(backup) / 1048576.0))

    con = sqlite3.connect(DB, timeout=30)
    try:
        con.execute("PRAGMA temp_store=MEMORY")
        before = distribution(con)
        total = con.execute("SELECT COUNT(*) FROM quota_2017_full").fetchone()[0]
        res = recompute(con)
        after = distribution(con)
        ocr = con.execute(
            "SELECT COUNT(*) FROM quota_2017_full WHERE 来源 LIKE '%OCR名称%'").fetchone()[0]
    finally:
        con.close()

    print("总行数：%d" % total)
    print("改前分布：")
    for s, n in before:
        print("  %6d  %s" % (n, s))
    print("改后分布：")
    for s, n in after:
        print("  %6d  %s" % (n, s))
    print("matched=%d changed=%d｜仍标 OCR名称=%d" % (res["matched"], res["changed"], ocr))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
