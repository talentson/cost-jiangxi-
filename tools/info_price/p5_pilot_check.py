# -*- coding: utf-8 -*-
"""校验 P5 试点取到的 93 个单位：与库内推断单位比对一致率，并估算 2021-06 新硬错误率。"""
import csv, sqlite3, sys
from collections import Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
P = r"D:\dsh\计价软件\out\信息价\_gate\p5_pilot_202106.csv"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = {r["id"]: dict(r) for r in con.execute("""select id,ifnull(unit_norm,'') un, ifnull(unit,'') unit
        from info_price""")}
recs = list(csv.DictReader(open(P, encoding="utf-8-sig")))
tot = con.execute("select count(*) from info_price where issue='2021-06'").fetchone()[0]
he = con.execute("select count(*) from info_price where issue='2021-06' and ifnull(hard_error,'')<>''").fetchone()[0]
con.close()

same = diff = noinf = 0
for r in recs:
    if r["判定"] != "可回填":
        continue
    u = rows[int(r["id"])]["un"]
    if not u:
        noinf += 1
        continue
    got = r["带内单位"].strip().lower()
    exp = u.lower()
    hit = (got == exp) or (got in ("吨",) and exp == "t") or (got in ("米",) and exp == "m") \
          or (got in ("平方米", "m²") and exp == "m2") or (got in ("立方米", "m³") and exp == "m3")
    same += 1 if hit else 0
    diff += 0 if hit else 1
print("可回填 93 行中：与库内推断单位一致 %d、不一致 %d、库内无推断 %d" % (same, diff, noinf))
print("一致率（按可比）= %.1f%%" % (100.0 * same / max(1, same + diff)))
print("\n估算：若 93 行全部回填且价格可判，2021-06 硬错误 %d → %d，硬错误率 %.3f%% → %.3f%%"
      % (he, he - 93, 100.0 * he / tot, 100.0 * (he - 93) / tot))
print("（下限估计：只回填一致的 %d 行 → %.3f%%）" % (same, 100.0 * (he - same) / tot))
print("\n不一致样例 5 条：")
n = 0
for r in recs:
    if r["判定"] != "可回填":
        continue
    u = rows[int(r["id"])]["un"]
    got = r["带内单位"].strip().lower()
    if u and got != u.lower() and n < 5:
        print("   p%-4s %-18s 带内 %-5r 库推断 %-4s" % (r["页"], r["名称"][:18], r["带内单位"], u))
        n += 1
