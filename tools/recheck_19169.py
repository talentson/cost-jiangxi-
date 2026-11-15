# -*- coding: utf-8 -*-
"""复核：① 19,169 行覆盖的 DBID 到底是几个 ② 三轴CSV与registry当前行数 ③ 470 条来源"""
import os, csv, sqlite3, collections

OD = r"D:\dsh\计价软件\out"
F = os.path.join(OD, "gsp_24清单_工程量计算规则_0.csv")

rows = list(csv.DictReader(open(F, encoding="utf-8-sig", newline="")))
dbid = collections.Counter(r.get("DBID", "") for r in rows)
print("== 19,169 行 DBID 实际分布")
for k, v in dbid.most_common():
    print("   DBID %-8s %6d" % (k, v))
print("   不同 DBID 数 = %d" % len(dbid))
codes = collections.Counter((r.get("Code") or "")[:2] for r in rows)
print("   Code 前2位 top6 =", codes.most_common(6))
units = collections.Counter(r.get("Unit", "") for r in rows)
print("   Unit top6 =", units.most_common(6))

print("")
print("== 当前行数")
n = sum(1 for _ in csv.DictReader(open(os.path.join(OD, "三轴家底清单.csv"), encoding="utf-8-sig", newline="")))
print("   三轴家底清单.csv =", n, "行")
con = sqlite3.connect(os.path.join(OD, "gld.sqlite"))
c = con.cursor()
print("   standard_registry =", c.execute("SELECT COUNT(*) FROM standard_registry").fetchone()[0], "行")
for r in c.execute("SELECT domain, COUNT(*) FROM standard_registry GROUP BY domain"):
    print("      ", r)
print("   bq_rule =", c.execute("SELECT COUNT(*) FROM bq_rule").fetchone()[0])
for r in c.execute("SELECT standard, COUNT(*) FROM bq_rule GROUP BY standard"):
    print("      ", r)
con.close()

print("")
print("== 470 条候选来源（std2024）")
for pat in ["std2024", "2024房建", "470"]:
    hits = [f for f in os.listdir(OD) if pat in f.lower()]
    print("   文件名含 %-10s: %s" % (pat, hits[:6]))
