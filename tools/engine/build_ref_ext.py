# -*- coding: utf-8 -*-
"""把 NAS 806 对配对升格为「带项目特征」的参考库，并重测 2017 召回。

产物：表 bill_quota_ref_ext(清单编码, 项目特征, 定额编号, 定额名称, 含量, 来源文件)
"""
import sqlite3
import sys

sys.path.insert(0, r"D:\dsh\计价软件")
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"
con = sqlite3.connect(DB)
cur = con.cursor()

std = {}
for code, feat in cur.execute('SELECT "项目编码","项目特征" FROM std13_bill'):
    key = "".join(ch for ch in str(code or "") if ch.isdigit())[:9]
    if key:
        std.setdefault(key, feat or "")

src = cur.execute(
    "SELECT 清单编码, 定额编号, 定额名称, 含量, 来源文件 FROM bill_quota_map_nas_mapped"
).fetchall()
cur.execute("DROP TABLE IF EXISTS bill_quota_ref_ext")
cur.execute("""CREATE TABLE bill_quota_ref_ext(
  清单编码 TEXT, 项目特征 TEXT, 定额编号 TEXT, 定额名称 TEXT, 含量 REAL, 来源文件 TEXT)""")
rows = []
for code, quota, name, qty, srcf in src:
    key = "".join(ch for ch in str(code or "") if ch.isdigit())[:9]
    rows.append((code, std.get(key, ""), quota, name, qty, srcf))
cur.executemany("INSERT INTO bill_quota_ref_ext VALUES (?,?,?,?,?,?)", rows)
con.commit()
n = cur.execute("SELECT COUNT(*) FROM bill_quota_ref_ext").fetchone()[0]
withfeat = cur.execute(
    "SELECT COUNT(*) FROM bill_quota_ref_ext WHERE trim(ifnull(项目特征,''))<>''").fetchone()[0]
print(f"bill_quota_ref_ext：{n} 条，其中带特征 {withfeat} 条")
con.close()
