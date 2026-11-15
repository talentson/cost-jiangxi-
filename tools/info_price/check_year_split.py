# -*- coding: utf-8 -*-
"""按年 & 逐期两种口径对照：已隔离(=hard_error 行) / unusable(=usable=0 全部) / 推断待验。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
cur = c.cursor()
print("== 按年 ==")
print("年   行数     已隔离(hard)  隔离%     unusable   unusable%  推断待验  推断%")
for y in ("2021", "2023", "2024", "2025", "2026"):
    n = cur.execute("select count(*) from info_price where year=?", (y,)).fetchone()[0]
    h = cur.execute("select count(*) from info_price where year=? and ifnull(hard_error,'')<>''", (y,)).fetchone()[0]
    u = cur.execute("select count(*) from info_price where year=? and usable=0", (y,)).fetchone()[0]
    i = cur.execute("select count(*) from info_price where year=? and ifnull(unit_src,'') like '推断%'", (y,)).fetchone()[0]
    print("%-4s %7d %8d %8.3f%% %9d %8.3f%% %8d %7.3f%%"
          % (y, n, h, 100.0 * h / n, u, 100.0 * u / n, i, 100.0 * i / n))
print("\n合计 hard %d / unusable %d / inferred %d"
      % (cur.execute("select count(*) from info_price where ifnull(hard_error,'')<>''").fetchone()[0],
         cur.execute("select count(*) from info_price where usable=0").fetchone()[0],
         cur.execute("select count(*) from info_price where ifnull(unit_src,'') like '推断%'").fetchone()[0]))
print("\n== 2021-06 ==")
print("  hard %d / unusable %d / inferred %d"
      % (cur.execute("select count(*) from info_price where issue='2021-06' and ifnull(hard_error,'')<>''").fetchone()[0],
         cur.execute("select count(*) from info_price where issue='2021-06' and usable=0").fetchone()[0],
         cur.execute("select count(*) from info_price where issue='2021-06' and ifnull(unit_src,'') like '推断%'").fetchone()[0]))
print("\n== H3_INFERRED_UNIT 残留检查 ==")
print("  hard_error 含 H3_INFERRED_UNIT 的行：%d"
      % cur.execute("select count(*) from info_price where hard_error like '%H3_INFERRED%'").fetchone()[0])
print("  review_flag='INFERRED_PENDING'：%d" % cur.execute("select count(*) from info_price where review_flag='INFERRED_PENDING'").fetchone()[0])
print("  unit_src='推断·同名唯一'：%d" % cur.execute("select count(*) from info_price where unit_src='推断·同名唯一'").fetchone()[0])
print("\ninfo_meta 相关键：")
for r in cur.execute("select key,value from info_meta where key in ('hard_gate_unhandled','quarantined_rows','inferred_pending','hard_gate_two_numbers')"):
    print("  %-22s %s" % (r["key"], r["value"]))
c.close()
