# -*- coding: utf-8 -*-
"""用 nas_quota_code_map.csv 生成 bill_quota_map_nas_mapped（库内编号版金样本）。"""
import csv
import io
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
MAP = os.path.join(WS, "out", "nas_quota_code_map.csv")

mapping = {}
with io.open(MAP, encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f):
        if r["映射编号"]:
            mapping[r["原编号"]] = r["映射编号"]

con = sqlite3.connect(DB)
cur = con.cursor()
src = cur.execute("SELECT 清单编码, 定额编号, 定额名称, 含量, 来源文件 FROM bill_quota_map_nas").fetchall()
rows, seen = [], set()
for bill, no, name, qty, src_file in src:
    mapped = mapping.get(str(no))
    if not mapped:
        continue
    key = (bill, mapped)
    if key in seen:
        continue
    seen.add(key)
    rows.append((bill, mapped, name, qty, src_file))
cur.execute("DROP TABLE IF EXISTS bill_quota_map_nas_mapped")
cur.execute("""CREATE TABLE bill_quota_map_nas_mapped(
  清单编码 TEXT, 定额编号 TEXT, 定额名称 TEXT, 含量 REAL, 来源文件 TEXT)""")
cur.executemany("INSERT INTO bill_quota_map_nas_mapped VALUES (?,?,?,?,?)", rows)
con.commit()
print("入库", len(rows), "行；清单", cur.execute("SELECT COUNT(DISTINCT 清单编码) FROM bill_quota_map_nas_mapped").fetchone()[0])
con.close()
