# -*- coding: utf-8 -*-
"""用 13 清单标准库补全参考库缺失的项目特征（只补空值，不覆盖已有原文）。"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"

con = sqlite3.connect(DB)
cur = con.cursor()
std = {}
for code, name, feat in cur.execute('SELECT "项目编码","项目名称","项目特征" FROM std13_bill'):
    key = "".join(ch for ch in str(code or "") if ch.isdigit())[:9]
    if key:
        std.setdefault(key, (name or "", feat or ""))

rows = cur.execute("SELECT rowid, 清单编码, 项目特征 FROM bill_quota_ref").fetchall()
filled = 0
for rowid, code, feat in rows:
    if (feat or "").strip():
        continue
    key = "".join(ch for ch in str(code or "") if ch.isdigit())[:9]
    got = std.get(key)
    if got and got[1].strip():
        cur.execute("UPDATE bill_quota_ref SET 项目特征=? WHERE rowid=?", (got[1][:300], rowid))
        filled += 1
con.commit()
total = cur.execute("SELECT COUNT(*) FROM bill_quota_ref").fetchone()[0]
empty = cur.execute("SELECT COUNT(*) FROM bill_quota_ref WHERE trim(ifnull(项目特征,''))=''").fetchone()[0]
con.close()
print(f"参考库 {total} 条，本次补特征 {filled} 条，仍空 {empty} 条")
