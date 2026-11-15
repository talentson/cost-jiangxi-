# -*- coding: utf-8 -*-
"""核 2021-06 景德镇市本级 176 行：哪些 usable=1 但单位不合格（引擎实测差 7 行）。"""
import sqlite3, sys
from collections import Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
from gate_units import BASE, unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()
rows = [dict(r) for r in cur.execute("""select id,page,seq,name,ifnull(spec,'') spec,unit,price,
        usable,ifnull(unit_norm,'') un,ifnull(unit_status,'') us,ifnull(suspect_reason,'') sr,
        ifnull(hard_error,'') he
        from info_price where issue='2021-06' and price_scope='CITY_市本级' and city like '%景德镇%'""")]
print("景德镇市本级 %d 行，usable=1 %d" % (len(rows), sum(1 for r in rows if r["usable"] == 1)))

bad = []
for r in rows:
    ok, un, why = unit_ok(r["unit"])
    ok2 = ok and (un in BASE) and (r["un"] in BASE)
    if not ok2:
        bad.append((r, why))
print("单位不合格 %d 行：" % len(bad))
for r, why in bad:
    print("   p%-4s %-22s %-8s 单位%-8r un=%-6r usable=%s he=%s %s"
          % (r["page"], r["name"][:22], r["spec"][:8], r["unit"], r["un"], r["usable"], r["he"], why))
print("\n其中 usable=1 的：%d 行" % sum(1 for r, _ in bad if r["usable"] == 1))
print("\n单位值分布：", dict(Counter(r["unit"] for r in rows).most_common(10)))
con.close()
