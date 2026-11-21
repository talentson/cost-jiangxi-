# -*- coding: utf-8 -*-
r"""费率表两条事实核对（Chief 2026-11-19 派）：specialty 数量、顿号两写法。

用法：python tools\real\check_fee_rate_specialties.py
数据源：out\gld_derived.sqlite（mode=ro）
"""
import sqlite3
import sys


def main() -> int:
    c = sqlite3.connect("file:out/gld_derived.sqlite?mode=ro", uri=True)
    print("specialty 名称数 %d ｜ specialty_id 数 %d"
          % (c.execute("SELECT COUNT(DISTINCT specialty) FROM fee_rate_2004").fetchone()[0],
             c.execute("SELECT COUNT(DISTINCT specialty_id) FROM fee_rate_2004").fetchone()[0]))
    for s, n in c.execute("SELECT specialty, COUNT(*) FROM fee_rate_2004 "
                          "GROUP BY specialty ORDER BY 2 DESC"):
        print("   %-34s %d" % (s, n))

    print("\n合计 %d 行" % c.execute("SELECT COUNT(*) FROM fee_rate_2004").fetchone()[0])

    print("\n顿号两写法（同专业两种名）：")
    for s, sid, n in c.execute("SELECT specialty, specialty_id, COUNT(*) FROM fee_rate_2004 "
                               "WHERE specialty LIKE '混凝土%' GROUP BY specialty, specialty_id"):
        print("   %-30s id=%-6s %d 行" % (repr(s), sid, n))

    print("\n轨交 7 族每族行数：")
    for s, n in c.execute("SELECT specialty, COUNT(*) FROM fee_rate_2004 "
                          "WHERE specialty IN ('明挖工程','暗挖工程','盾构工程','轨道工程',"
                          "'地铁安装工程','桥涵工程','轨交机械大型土石方工程') "
                          "GROUP BY specialty ORDER BY specialty"):
        print("   %-28s %d" % (s, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
