# -*- coding: utf-8 -*-
"""组长自检：只读复核信息价库终值（不写库、不改任何产物）。"""
import sqlite3, os, json

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
c = con.cursor()


def q(sql, *a):
    c.execute(sql, a)
    return c.fetchone()[0]


print("=== 1. 库规模 ===")
rows = q("select count(*) from info_price")
usable = q("select count(*) from info_price where usable=1")
unusable = q("select count(*) from info_price where usable=0")
print(f"rows={rows} usable={usable} unusable={unusable} pct={unusable/rows*100:.3f}%")

print("\n=== 2. 六项互斥（按 suspect_reason × usable=0） ===")
c.execute("select ifnull(suspect_reason,'(null)') r, count(*) n from info_price where usable=0 group by r order by n desc")
parts = c.fetchall()
tot = 0
for r, n in parts:
    print(f"  {r:20s} {n:7d}")
    tot += n
print(f"  合计 {tot}  (应等于 unusable {unusable})  match={tot==unusable}")

print("\n=== 3. hard_error 字段口径 ===")
hard_nonnull = q("select count(*) from info_price where hard_error is not null and hard_error<>''")
h123 = q("select count(*) from info_price where hard_error like '%H1%' or hard_error like '%H2%' or hard_error like '%H3%'")
h5 = q("select count(*) from info_price where hard_error like '%H5%'")
both = q("select count(*) from info_price where (hard_error like '%H3%') and (hard_error like '%H5%')")
print(f"  hard_error 非空 = {hard_nonnull}")
print(f"  含 H1/H2/H3    = {h123}")
print(f"  含 H5          = {h5}")
print(f"  H3&H5 组合行   = {both}")
print(f"  校验 h123 + h5 - both = {h123 + h5 - both}  (应等于非空 {hard_nonnull})")

print("\n=== 4. 残标检查：usable=1 却带单位类 reason ===")
c.execute("select count(*) from info_price where usable=1 and suspect_reason in ('UNIT_WRONG','UNIT_MISSING')")
print(f"  usable=1 且 suspect_reason∈(UNIT_WRONG,UNIT_MISSING): {c.fetchone()[0]}")
c.execute("select id, unit, city, suspect_reason, hard_error from info_price where id between 145680 and 145685")
for r in c.fetchall():
    print("   ", r)

print("\n=== 5. 2021-06 期级 ===")
p_rows = q("select count(*) from info_price where period='2021-06'")
p_hard = q("select count(*) from info_price where period='2021-06' and (hard_error like '%H1%' or hard_error like '%H2%' or hard_error like '%H3%')")
p_un = q("select count(*) from info_price where period='2021-06' and usable=0")
print(f"  rows={p_rows} hard(H1/H2/H3)={p_hard} pct={p_hard/p_rows*100:.3f}% unusable={p_un} ({p_un/p_rows*100:.3f}%)")
c.execute("select ifnull(suspect_reason,'(null)') r, count(*) n from info_price where period='2021-06' and usable=0 group by r order by n desc")
pp = c.fetchall()
print("  分项:", pp, " 和=", sum(n for _, n in pp), " match=", sum(n for _, n in pp) == p_un)

print("\n=== 6. 2021-06 池级（景德镇市本级） ===")
pool = q("select count(*) from info_price where period='2021-06' and city like '%景德镇%'")
pool_u = q("select count(*) from info_price where period='2021-06' and city like '%景德镇%' and usable=1")
print(f"  pool={pool} usable={pool_u} unusable={pool-pool_u}")

print("\n=== 7. 状态分布（城市列位校验.json） ===")
J = r"D:\dsh\计价软件\out\信息价\城市列位校验.json"
d = json.load(open(J, encoding="utf-8"))
per = d.get("periods") if isinstance(d, dict) else d
if isinstance(per, dict):
    per = list(per.values())
from collections import Counter
print(" ", Counter(p.get("status") for p in per))
print("  hard_error_rows 合计 =", sum(p.get("hard_error_rows") or 0 for p in per))
print("  note_misread_rows 合计 =", sum(p.get("note_misread_rows") or 0 for p in per))
con.close()
