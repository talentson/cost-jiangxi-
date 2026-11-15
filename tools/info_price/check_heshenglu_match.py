# -*- coding: utf-8 -*-
"""独立复算：期次清单 + 合盛路需计价材料 × 2021-06 景德镇 176 行交集。"""
import re
import sqlite3
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
IP = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
PJ = r"D:\dsh\计价软件\out\projects\real\白改黑-合盛路\project.db"

con = sqlite3.connect(IP)
cur = con.cursor()
print("== 期数 ==", cur.execute("select count(distinct issue) from info_price").fetchone()[0])
print("== 按年 ==")
for r in cur.execute("select substr(issue,1,4) y, count(distinct issue) from info_price group by y order by y"):
    print("   ", r)
print("== 2021 各期行数 ==", cur.execute(
    "select issue, count(*) from info_price where issue like '2021-%' group by issue order by issue").fetchall())
pool = list(cur.execute("""select name,spec,unit,price,tax,page from info_price
    where issue='2021-06' and city='景德镇' and price_scope like 'CITY%' and usable=1"""))
con.close()
print("== 景德镇可用行 ==", len(pool))


def norm(s):
    s = (s or "").strip()
    s = re.sub(r"[（）()\s　]", "", s)
    s = re.sub(r"(?i)[×xX*]", "x", s)
    return s


pj = sqlite3.connect(PJ)
pc = pj.cursor()
print("== kind 分布(v2) ==", pc.execute(
    "select kind, count(*) from resource_version where ver='v2' group by kind order by 2 desc").fetchall())
mats = list(pc.execute("""select name, spec, unit, qty, budget_price, market_price
    from resource_version where ver='v2' and kind='材料'"""))
print("材料行(v2)", len(mats))
need = [m for m in mats if (m[3] or 0) > 0 and (m[2] or "").strip() not in ("", "元")]
print("需计价(有量且非元)", len(need))
pj.close()

pool_by_norm = {}
for p in pool:
    pool_by_norm.setdefault(norm(p[0]), []).append(p)

hit, hit_rows = 0, 0
matched = []
for m in need:
    k = norm(m[0])
    if k in pool_by_norm:
        hit += 1
        hit_rows += 1
        matched.append((m[0], m[2], pool_by_norm[k][0][0], pool_by_norm[k][0][2], pool_by_norm[k][0][3]))
print(f"\n名称精确命中：材料种数 {hit}/{len(need)}，行 {hit_rows}/{len(need)}")
for x in matched[:30]:
    print("   ", x)

print("\n== 需计价材料名（前 40）==")
for m in need[:40]:
    print("   ", m[0], "|", m[1], "|", m[2], "| qty", m[3], "| 基价", m[4])
