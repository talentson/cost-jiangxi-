# -*- coding: utf-8 -*-
"""把「三本清单 + 两本定额 + 配套规则/价格」全部并入 sjms_quota.sqlite。

三本清单：sjms 清单库(2004/06) / 13 清单(GB50854-2013) / 2024 清单(GBT50854 六列)
两本定额：sjms 定额库(2004/06) / 2017 房建装饰+机械台班（OCR 索引）
配套：清单计算规则 78k、清单特征 17.8k、清单工作内容 17.5k、定额逐条说明 33.9k、材料价格库 67.5k
"""
import csv
import io
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
SRC = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
OUT = os.path.join(WS, "out")

JOBS = [
    (os.path.join(OUT, "std2024", "GBT50854_清单项目_六列.csv"), "bill_2024"),
    (os.path.join(OUT, "std2024", "GBT50854_清单项目.csv"), "bill_2024_full"),
    (os.path.join(SRC, "清单计算规则.csv"), "bill_rules"),
    (os.path.join(OUT, "清单特征.csv"), "bill_feature"),
    (os.path.join(OUT, "清单工作内容.csv"), "bill_work"),
    (os.path.join(SRC, "定额逐条说明.csv"), "quota_notes"),
    (os.path.join(SRC, "材料价格库.csv"), "material_price"),
]

con = sqlite3.connect(DB)
cur = con.cursor()
for path, table in JOBS:
    if not os.path.exists(path):
        print("MISS", table, path)
        continue
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        header = next(rd)
        header = [h.strip() for h in header]
        cur.execute(f'DROP TABLE IF EXISTS "{table}"')
        cols = ", ".join('"%s"' % h.replace('"', '""') for h in header)
        cur.execute(f'CREATE TABLE "{table}" ({cols})')
        ph = ",".join(["?"] * len(header))
        n = 0
        batch = []
        for row in rd:
            row = (row + [""] * len(header))[: len(header)]
            batch.append(tuple(row))
            n += 1
            if len(batch) >= 5000:
                cur.executemany(f'INSERT INTO "{table}" VALUES ({ph})', batch)
                batch = []
        if batch:
            cur.executemany(f'INSERT INTO "{table}" VALUES ({ph})', batch)
    print(f"{table:16s} {n:>7d} 行  列={header[:6]}{'…' if len(header) > 6 else ''}")

# 常用索引
cur.executescript("""
CREATE INDEX IF NOT EXISTS idx_b24_code ON bill_2024("项目编码");
CREATE INDEX IF NOT EXISTS idx_br_code ON bill_rules("清单编码");
CREATE INDEX IF NOT EXISTS idx_mat_code ON material_price("材料编码");
CREATE INDEX IF NOT EXISTS idx_notes_no ON quota_notes("定额编号");
""")
con.commit()
print("\n== 最终库内表 ==")
for (t,) in cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
    n = cur.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
    print("  %-18s %8d" % (t, n))
print("库大小 %.1f MB" % (os.path.getsize(DB) / 1e6))
con.close()
