# -*- coding: utf-8 -*-
"""最终口径核对：H1/H2/H3、H5、重叠、unusable 与六项关系。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
q = {
    "rows": "1=1",
    "usable=0": "usable=0",
    "hard非空": "hard_error is not null and hard_error<>''",
    "H1/H2/H3": "(hard_error like '%H1_%' or hard_error like '%H2_%' or hard_error like '%H3_%')",
    "H5": "hard_error like '%H5%'",
    "H3且H5": "(hard_error like '%H5%') and (hard_error like '%H1_%' or hard_error like '%H2_%' or hard_error like '%H3_%')",
    "unit_missing(usable=0)": "usable=0 and suspect_reason='UNIT_MISSING'",
    "unit_wrong(usable=0)": "usable=0 and suspect_reason='UNIT_WRONG'",
    "seq(usable=0)": "usable=0 and suspect_reason like '%序号连带%'",
    "city_unknown(usable=0)": "usable=0 and suspect_reason='CITY_UNKNOWN'",
    "no_reason(usable=0)": ("usable=0 and (hard_error is null or hard_error='') "
                             "and (suspect_reason is null or suspect_reason='')"),
}
vals = {}
for k, w in q.items():
    vals[k] = cur.execute(f"select count(*) from info_price where {w}").fetchone()[0]
    print(f"{k:24} {vals[k]:>7}")
print("\n恒等式：H1/H2/H3 + H5 − 重叠 =", vals["H1/H2/H3"] + vals["H5"] - vals["H3且H5"], "（应=hard非空", vals["hard非空"], "）")
print("2021-06 单期：")
print("  rows/unusable/H1H2H3/H5:", cur.execute(
    "select count(*), sum(usable=0), "
    "sum(hard_error like '%H1_%' or hard_error like '%H2_%' or hard_error like '%H3_%'), "
    "sum(hard_error like '%H5%') from info_price where issue='2021-06'").fetchone())
con.close()
