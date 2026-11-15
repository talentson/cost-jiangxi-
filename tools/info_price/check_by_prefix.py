# -*- coding: utf-8 -*-
"""按「期次前缀」而非 year 列分组（与 Chief 口径一致），并核对 year 列与期次是否一致。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
cur = c.cursor()
print("== 按期次前缀 ==")
print("前缀  行数     已隔离(hard)  隔离%    unusable  unusable%  推断待验")
for y in ("2021", "2023", "2024", "2025", "2026"):
    w = "issue like '%s%%'" % y
    n = cur.execute("select count(*) from info_price where " + w).fetchone()[0]
    h = cur.execute("select count(*) from info_price where " + w + " and ifnull(hard_error,'')<>''").fetchone()[0]
    u = cur.execute("select count(*) from info_price where " + w + " and usable=0").fetchone()[0]
    i = cur.execute("select count(*) from info_price where " + w + " and ifnull(unit_src,'') like '推断%'").fetchone()[0]
    print("%-5s %7d %8d %8.3f%% %9d %8.3f%% %8d" % (y, n, h, 100.0 * h / n, u, 100.0 * u / n, i))

print("\n== year 列与期次前缀不一致的期次 ==")
for r in cur.execute("""select issue, year, count(*) c from info_price
                        group by issue, year having substr(issue,1,4)<>year"""):
    print("  %-28s year=%-6s 行 %d" % (r["issue"][:28], r["year"], r["c"]))
c.close()
