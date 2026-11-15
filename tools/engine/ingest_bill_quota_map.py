# -*- coding: utf-8 -*-
"""并入「清单→定额映射」真案表，并核对三套 2017 定额块索引版本的行数/差异。"""
import csv
import io
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"
MAP = r"D:\文档\个人知识库\data\清单定额映射.csv"
SRC = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"

con = sqlite3.connect(DB)
cur = con.cursor()
with io.open(MAP, encoding="utf-8-sig", newline="") as f:
    rd = csv.reader(f)
    header = [h.strip() for h in next(rd)]
    cur.execute("DROP TABLE IF EXISTS bill_quota_map")
    cur.execute("CREATE TABLE bill_quota_map (%s)" % ", ".join('"%s"' % h.replace('"', '""') for h in header))
    rows = [(r + [""] * len(header))[: len(header)] for r in rd]
cur.executemany("INSERT INTO bill_quota_map VALUES (%s)" % ",".join(["?"] * len(header)), rows)
con.commit()
print("bill_quota_map:", cur.execute("SELECT COUNT(*) FROM bill_quota_map").fetchone()[0], "行")

# 三套 2017 索引版本
vers = {
    "std17": os.path.join(SRC, "std17", "2017房建装饰_定额块索引.csv"),
    "std17_tb1": os.path.join(SRC, "std17_tb1", "2017房建装饰_定额块索引.csv"),
    "std17_tb2": os.path.join(SRC, "std17_tb2", "2017房建装饰_定额块索引.csv"),
}
for name, p in vers.items():
    if not os.path.exists(p):
        print(name, "缺")
        continue
    with io.open(p, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        head = next(rd)
        n = sum(1 for _ in rd)
    print("%-10s %6d 行  列=%s" % (name, n, head[:6]))

# 映射表的覆盖情况
print("\n映射表口径：")
for row in cur.execute('SELECT "溯源级", COUNT(*) FROM bill_quota_map GROUP BY 1'):
    print("  溯源级", row)
for row in cur.execute('SELECT "复核状态", COUNT(*) FROM bill_quota_map GROUP BY 1'):
    print("  复核状态", row)
print("  涉及工程数:", cur.execute('SELECT COUNT(DISTINCT "清单名称") FROM bill_quota_map').fetchone()[0])
con.close()
