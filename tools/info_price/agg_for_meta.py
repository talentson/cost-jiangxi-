# -*- coding: utf-8 -*-
"""给 info_meta 校准用的实测数：按年份组汇总硬错误与期行数（口径 H1/H2/H3）。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\信息价\info_price.sqlite?mode=ro", uri=True)
c = con.cursor()

HARD = "(hard_error like '%H1%' or hard_error like '%H2%' or hard_error like '%H3%')"

def agg(where=""):
    c.execute(f"select count(*), sum(case when {HARD} then 1 else 0 end) "
              f"from info_price {('where '+where) if where else ''}")
    n, h = c.fetchone()
    return n, h

for label, w in [("全库", ""),
                 ("2021 八期", "year='2021'"),
                 ("2023–26", "year in ('2023','2024','2025','2026')")]:
    n, h = agg(w)
    print(f"{label:10s} rows={n:7d} hard={h:5d} = {h/n*100:.3f}%")

print("\n2021 逐期：")
c.execute(f"""select period, count(*) n, sum(case when {HARD} then 1 else 0 end) h
from info_price where year='2021' group by period order by period""")
for p, n, h in c.fetchall():
    print(f"  {p} rows={n:6d} hard={h:4d} {h/n*100:.3f}%")

print("\n2023–26 按年：")
c.execute(f"""select year, count(*) n, sum(case when {HARD} then 1 else 0 end) h
from info_price where year in ('2023','2024','2025','2026') group by year order by year""")
for y, n, h in c.fetchall():
    print(f"  {y} rows={n:6d} hard={h:4d} {h/n*100:.3f}%")

print("\n离群待判（suspect_flag PENDING_50X）行数：")
c.execute("select count(*) from info_price where suspect_flag='PENDING_50X'")
print("  ", c.fetchone()[0])
print("price_src='OCR_REPAIR' 行数：")
c.execute("select count(*) from info_price where price_src='OCR_REPAIR'")
print("  ", c.fetchone()[0])
print("usable=1 且 review_flag='INFERRED_PENDING' 行数：")
c.execute("select count(*) from info_price where usable=1 and review_flag='INFERRED_PENDING'")
print("  ", c.fetchone()[0])
con.close()
