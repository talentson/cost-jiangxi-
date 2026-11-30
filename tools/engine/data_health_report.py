# -*- coding: utf-8 -*-
"""数据完整性体检：按版次/册统计 定额条目、基价、消耗量、三费、名称单位。"""
from __future__ import annotations

import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")


def main() -> int:
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    q = lambda s, a=(): con.execute(s, a).fetchone()[0]

    print("=== 一、定额库按书（quota_book）===")
    rows = con.execute("""
        SELECT 书, COUNT(*),
               SUM(CASE WHEN ifnull(基价,0)>0 THEN 1 ELSE 0 END),
               SUM(CASE WHEN length(trim(ifnull(名称,'')))>=4 THEN 1 ELSE 0 END),
               SUM(CASE WHEN trim(ifnull(单位,''))<>'' THEN 1 ELSE 0 END)
        FROM quota_book GROUP BY 书 ORDER BY 2 DESC""").fetchall()
    print("%-12s %8s %8s %8s %8s" % ("书", "条目", "有基价", "有名称", "有单位"))
    for b, n, p, nm, u in rows:
        print("%-12s %8d %8d %8d %8d" % (b, n, p, nm, u))

    print("\n=== 二、消耗量（consumption）===")
    tot = q("SELECT COUNT(*) FROM consumption")
    with_cons = q("SELECT COUNT(DISTINCT 定额编号) FROM consumption")
    print("消耗量行 %d｜覆盖定额 %d 条｜quota 表 %d 条" % (tot, with_cons, q("SELECT COUNT(*) FROM quota")))
    for lib, n in con.execute(
            "SELECT ifnull(库,''), COUNT(*) FROM consumption GROUP BY 1 ORDER BY 2 DESC LIMIT 8"):
        print("   来源库 %-14s %d" % (lib or "(空)", n))

    print("\n=== 三、三费（quota_book_fee / quota_2017_full）===")
    n1 = q("SELECT COUNT(*) FROM quota_book_fee WHERE 状态='OK'")
    n2 = q("SELECT COUNT(*) FROM quota_2017_full WHERE 人工费>0")
    print("quota_book_fee OK %d｜quota_2017_full 带人工费 %d" % (n1, n2))
    for b in ("安装", "市政", "房建"):
        n = q("SELECT COUNT(*) FROM quota_2017_full WHERE 书=?", (b,))
        print("   %s %d" % (b, n))

    print("\n=== 四、单价基准（price_calc / book_price）===")
    print("quota_price_calc %d｜quota_book_price %d｜material_price %d"
          % (q("SELECT COUNT(*) FROM quota_price_calc"),
             q("SELECT COUNT(*) FROM quota_book_price"),
             q("SELECT COUNT(*) FROM material_price")))
    mp = con.execute("SELECT ifnull(库,''), COUNT(*), SUM(CASE WHEN CAST(ifnull(价格,0) AS REAL)>0 "
                     "THEN 1 ELSE 0 END) FROM material_price GROUP BY 1 ORDER BY 2 DESC LIMIT 8").fetchall()
    for lib, n, p in mp:
        print("   材料库 %-10s %6d 行，有价 %6d" % (lib or "(空)", n, p))

    print("\n=== 五、清单标准（std13 / std17 / bill_2024）===")
    print("std13_bill %d｜std13_bill_std %d｜std17_item_v2 %d｜bill_2024 %d"
          % (q("SELECT COUNT(*) FROM std13_bill"), q("SELECT COUNT(*) FROM std13_bill_std"),
             q("SELECT COUNT(*) FROM std17_item_v2"), q("SELECT COUNT(*) FROM bill_2024")))
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
