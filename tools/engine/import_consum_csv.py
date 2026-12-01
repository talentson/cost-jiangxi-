# -*- coding: utf-8 -*-
"""导入 GBQ4 批量导出的消耗量 CSV（按册），建 quota_consum_full 并做三方校验。"""
from __future__ import annotations

import csv
import glob
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
SRC = os.path.join(ROOT, "消耗量按册")


def main() -> int:
    files = sorted(glob.glob(os.path.join(SRC, "*.csv")))
    if not files:
        print("未找到消耗量 CSV")
        return 1
    con = sqlite3.connect(DB)
    con.execute("DROP TABLE IF EXISTS quota_consum_full")
    con.execute("""CREATE TABLE quota_consum_full(
        册 TEXT, 子目编号 TEXT, 子目名称 TEXT, 子目单位 TEXT, 基价 REAL,
        人材机编号 TEXT, 人材机名称 TEXT, 人材机单位 TEXT, 单价 REAL, 消耗量 REAL, 类别 TEXT)""")
    total = 0
    for f in files:
        rows = []
        with open(f, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                def num(v):
                    try:
                        return float(str(v).replace(",", "") or 0)
                    except ValueError:
                        return 0.0
                rows.append((r.get("册", ""), r.get("子目编号", ""), r.get("子目名称", ""),
                             r.get("子目单位", ""), num(r.get("基价")), r.get("人材机编号", ""),
                             r.get("人材机名称", ""), r.get("人材机单位", ""),
                             num(r.get("单价")), num(r.get("消耗量")), r.get("类别", "")))
        con.executemany("INSERT INTO quota_consum_full VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        con.commit()
        total += len(rows)
        print("%-46s %7d 行" % (os.path.basename(f)[:44], len(rows)), flush=True)
    # 校验：Σ(消耗量×单价) 与 基价 对比（基价含全部人材机）
    q = con.execute("""
        SELECT 册, COUNT(DISTINCT 子目编号) n,
               SUM(CASE WHEN abs(calc - base) <= 0.05*base THEN 1 ELSE 0 END) ok
        FROM (SELECT 册, 子目编号, MAX(基价) base, SUM(消耗量*单价) calc
              FROM quota_consum_full GROUP BY 册, 子目编号)
        WHERE base > 0 GROUP BY 册
    """).fetchall()
    print("\n=== 校验（Σ消耗量×单价 vs 基价）===")
    for lib, n, ok in q:
        print("  %-52s %6d 条｜一致 %5d（%3.0f%%）" % (lib[:50], n, ok, 100.0 * ok / max(n, 1)))
    con.close()
    print("\n合计入库 %d 行" % total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
