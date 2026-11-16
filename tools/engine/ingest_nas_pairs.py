# -*- coding: utf-8 -*-
"""把 out/bill_quota_map_nas.csv 入库为 bill_quota_map_nas（去重键：清单编码+定额编号）。"""
import csv
import io
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
CSVP = os.path.join(WS, "out", "bill_quota_map_nas.csv")

rows = []
seen = set()
with io.open(CSVP, encoding="utf-8-sig", newline="") as f:
    rd = csv.DictReader(f)
    for r in rd:
        key = (r["清单编码"], r["定额编号"])
        if key in seen:
            continue
        seen.add(key)
        rows.append((r["清单编码"], r["定额编号"], r["定额名称"], r["含量"], r["来源文件"]))

con = sqlite3.connect(DB)
cur = con.cursor()
cur.execute("DROP TABLE IF EXISTS bill_quota_map_nas")
cur.execute("""CREATE TABLE bill_quota_map_nas(
  清单编码 TEXT, 定额编号 TEXT, 定额名称 TEXT, 含量 REAL, 来源文件 TEXT)""")
cur.executemany("INSERT INTO bill_quota_map_nas VALUES (?,?,?,?,?)", rows)
con.commit()
print("入库", cur.execute("SELECT COUNT(*) FROM bill_quota_map_nas").fetchone()[0], "行")
print("清单数", cur.execute("SELECT COUNT(DISTINCT 清单编码) FROM bill_quota_map_nas").fetchone()[0])
print("定额数", cur.execute("SELECT COUNT(DISTINCT 定额编号) FROM bill_quota_map_nas").fetchone()[0])
con.close()
