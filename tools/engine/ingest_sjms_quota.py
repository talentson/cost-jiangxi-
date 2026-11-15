# -*- coding: utf-8 -*-
"""M2-①：把 sjms 定额库 + 消耗量 导入独立 SQLite（不碰 gld.sqlite / jx_v2 的写者）。

产物：out\\sjms_quota.sqlite
  quota(库,编号) 主键；consumption 按定额编号索引
自检：逐条定额 基价 vs Σ(数量×单价)，差额 >0.01 的条数（应 ≈ 0）
"""
import csv
import os
import sqlite3
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
SRC = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"

if os.path.exists(DB):
    os.remove(DB)
con = sqlite3.connect(DB)
cur = con.cursor()
cur.executescript("""
CREATE TABLE quota(
  库 TEXT, 文件 TEXT, 记录号 INTEGER, 编号 TEXT, 编号2 TEXT, 名称 TEXT, 单位 TEXT,
  单位系数 REAL, 基价 REAL, 人工费 REAL, 材料费 REAL, 机械费 REAL, 其他 REAL,
  主材 REAL, 设备 REAL, 工作内容 TEXT, 消耗量合计 REAL, 与基价差额 REAL,
  消耗量校验 TEXT, PRIMARY KEY(库, 文件, 记录号));
CREATE TABLE consumption(
  库 TEXT, 文件 TEXT, 定额编号 TEXT, 材料编码 TEXT, 名称 TEXT, 单位 TEXT,
  单价 REAL, 数量 REAL, 合价 REAL);
""")

t0 = time.time()
with open(os.path.join(SRC, "定额库.csv"), encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
print("定额行:", len(rows))
conv = []
for r in rows:
    conv.append((
        r["库"], r["文件"], int(float(r["记录号"] or 0)), r["编号"], r["编号2"], r["名称"], r["单位"],
        float(r["单位系数"] or 0), float(r["基价"] or 0), float(r["人工费"] or 0),
        float(r["材料费"] or 0), float(r["机械费"] or 0), float(r["其他"] or 0),
        float(r["主材"] or 0), float(r["设备"] or 0), r["工作内容"],
        float(r["消耗量合计"] or 0), float(r["与基价差额"] or 0), r["消耗量校验"],
    ))
cur.executemany("INSERT OR REPLACE INTO quota VALUES (" + ",".join(["?"] * 19) + ")", conv)

with open(os.path.join(SRC, "消耗量.csv"), encoding="utf-8-sig", newline="") as f:
    cons = []
    for r in csv.DictReader(f):
        cons.append((
            r["库"], r["文件"], r["定额编号"], r["材料编码"], r["名称"], r["单位"],
            float(r["单价"] or 0), float(r["数量"] or 0), float(r["合价"] or 0),
        ))
print("消耗量行:", len(cons))
cur.executemany("INSERT INTO consumption VALUES (?,?,?,?,?,?,?,?,?)", cons)
cur.executescript("""
CREATE INDEX idx_cons_quota ON consumption(库, 定额编号);\nCREATE INDEX idx_quota_no ON quota(库, 编号);
CREATE INDEX idx_quota_name ON quota(名称);
CREATE INDEX idx_quota_no2 ON quota(编号2);
""")
con.commit()

# 自检：消耗量反算基价
q = cur.execute("""
SELECT q.库, q.编号, q.名称, q.基价, ROUND(SUM(c.数量*c.单价),3) AS calc, COUNT(c.定额编号)
FROM quota q LEFT JOIN consumption c ON c.库=q.库 AND c.定额编号=q.编号
GROUP BY q.库, q.文件, q.记录号
""").fetchall()
bad = [r for r in q if abs((r[3] or 0) - (r[4] or 0)) > 0.01]
print("定额条数:", len(q), "基价不符(>0.01):", len(bad), "闭合率: %.2f%%" % (100 * (1 - len(bad) / max(1, len(q)))))
for r in bad[:5]:
    print("  差异样本:", r)

print("库分布:", dict(cur.execute("SELECT 库, COUNT(*) FROM quota GROUP BY 库").fetchall()))
print("耗时 %.1fs, 文件 %.1f MB" % (time.time() - t0, os.path.getsize(DB) / 1e6))
con.close()
