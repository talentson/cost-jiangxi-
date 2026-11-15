# -*- coding: utf-8 -*-
"""复核 L1-07 数据侧修复：parse_t12 是否跳过「注」行、13 库 other_item 是否已清、恒等式是否仍成立。"""
import os
import re
import sqlite3

ROOT = r"D:\dsh\计价软件"
SRC = os.path.join(ROOT, "tools", "real", "build_real_dataset.py")
DB = os.path.join(ROOT, "out", "gld_derived.sqlite")

s = open(SRC, encoding="utf-8").read()
i = s.find("def parse_t12")
seg = s[i:i + 1400]
print("== parse_t12 跳过「注」行：", "注" in seg and ("startswith" in seg or "注" in seg))
for line in seg.splitlines():
    if "注" in line:
        print("   ", line.strip())

print("")
print("== 库内 other_item")
con = sqlite3.connect(DB)
c = con.cursor()
n = c.execute("SELECT COUNT(*) FROM real_other").fetchone()[0]
print("   real_other 行数:", n)
bad = c.execute("SELECT COUNT(*) FROM real_other WHERE name LIKE '注%'").fetchone()[0]
print("   name 以「注」开头:", bad)
print("   金额合计:", c.execute("SELECT SUM(amount), SUM(settle_amount) FROM real_other").fetchone())
rows = c.execute("SELECT DISTINCT name FROM real_other").fetchall()
print("   不同名称:", [r[0] for r in rows][:12])
print("")
print("== 13 路恒等式（表-08=表-04 分部分项 / 措施）")
bad_b = c.execute("SELECT COUNT(*) FROM real_road_check WHERE diff_boq NOT BETWEEN -0.02 AND 0.02").fetchone()[0]
bad_m = c.execute("SELECT COUNT(*) FROM real_road_check WHERE diff_measure NOT BETWEEN -0.02 AND 0.02").fetchone()[0]
print("   路数:", c.execute("SELECT COUNT(*) FROM real_road_check").fetchone()[0],
      " 分部分项不合:", bad_b, " 措施不合:", bad_m)
con.close()

print("")
print("== QA 固化的核验脚本")
p = os.path.join(ROOT, "tools", "qa", "verify_t12_fix.py")
print("   存在:", os.path.exists(p), (os.path.getsize(p) if os.path.exists(p) else ""))
