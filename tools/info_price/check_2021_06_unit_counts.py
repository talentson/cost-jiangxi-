# -*- coding: utf-8 -*-
"""核 2021-06 单位空/单位类硬错误的真实行数（数据侧报 129 行 / 21 页）。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\信息价\info_price.sqlite?mode=ro", uri=True)
c = con.cursor()
c.execute("""select (hard_error like '%H3_UNIT_MISSING%') miss,
                    (hard_error like '%H3_UNIT_UNRECOGNIZABLE%') unrec,
                    (hard_error like '%H1%' or hard_error like '%H2%') h12,
                    count(*)
             from info_price where period='2021-06' and usable=0
             group by 1,2,3""")
print("(MISS,UNREC,H12,n):")
tot = 0
for r in c.fetchall():
    print("  ", r)
    tot += r[3]
print("  合计 usable=0:", tot)
c.execute("select count(*) from info_price where period='2021-06' and usable=0 and (unit is null or unit='')")
print("unit 为空的行:", c.fetchone()[0])
c.execute("select count(distinct page) from info_price where period='2021-06' and usable=0 and (unit is null or unit='')")
print("unit 为空涉及页数:", c.fetchone()[0])
c.execute("""select count(*) from info_price where period='2021-06' and usable=0
             and (hard_error like '%H3_UNIT_MISSING%' or hard_error like '%H3_UNIT_UNRECOGNIZABLE%')""")
print("单位类硬错误（MISS 或 UNREC）:", c.fetchone()[0])
c.execute("""select count(distinct page) from info_price where period='2021-06' and usable=0
             and (hard_error like '%H3_UNIT_MISSING%' or hard_error like '%H3_UNIT_UNRECOGNIZABLE%')""")
print("其页数:", c.fetchone()[0])
con.close()
