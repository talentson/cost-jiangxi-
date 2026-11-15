# -*- coding: utf-8 -*-
"""交付前自检：SQLite 条数 + CSV 行数 + 关键恒等式。"""
import sqlite3, csv, os

OUT = r"D:\dsh\计价软件\out"
con = sqlite3.connect(os.path.join(OUT, "gld.sqlite"))
c = con.cursor()
print("== SQLite 条数")
for t in ["norm_item", "material", "clause", "std_conv", "text_table"]:
    print("  %-12s %d" % (t, c.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]))
print("  清单库分布:", c.execute("SELECT lib, COUNT(*) FROM clause GROUP BY lib").fetchall())
print("  房建2017 子目:",
      c.execute("SELECT COUNT(*) FROM norm_item WHERE book LIKE '%房屋建筑%'").fetchone()[0])
print("  房建2017 材料:",
      c.execute("SELECT COUNT(*) FROM material WHERE book LIKE '%房屋建筑%'").fetchone()[0])

print("== CSV 行数（不含表头）")
for fn in sorted(os.listdir(OUT)):
    if fn.endswith(".csv") and (fn.startswith("gld_") or fn.startswith("gsp_13清单") or fn.startswith("gsp_24清单")):
        p = os.path.join(OUT, fn)
        n = sum(1 for _ in csv.reader(open(p, encoding="utf-8-sig", newline=""))) - 1
        print("  %-34s %d" % (fn, n))

print("== 关键恒等式")
ok = c.execute("SELECT COUNT(*) FROM std_conv WHERE ABS(coef) > 0").fetchone()[0]
print("  std_conv 系数非零 =", ok)
con.close()
