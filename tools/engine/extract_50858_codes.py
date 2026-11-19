# -*- coding: utf-8 -*-
"""GB50858-2013（园林绿化计量规范）OCR → 抽 05/06* 编码，补进 std13_bill_std。"""
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
OCR_DIR = r"D:/dsh/计价软件/samples/规范2013/ocr50858"
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
PREFIX = ("05", "06")
BAD = ("按设计图示", "以", "说明", "度")

txt = [f for f in os.listdir(OCR_DIR) if f.endswith(".ocr.txt")][0]
text = open(os.path.join(OCR_DIR, txt), encoding="utf-8").read()
text = re.sub(r"\n?===== page \d+ =====\n?", "\n", text)

codes = {}
for m in re.finditer(r"(?<!\d)(\d{9})\s*([\u4e00-\u9fa5A-Za-z][^\n]{0,24})", text):
    code, name = m.group(1), m.group(2).strip("丨| ")
    if not code.startswith(PREFIX):
        continue
    if len(name) <= 1 or name.startswith(BAD):
        name = ""
    codes.setdefault(code, name)

con = sqlite3.connect(DB)
cur = con.cursor()
std = {str(r[0])[:9] for r in cur.execute('SELECT "项目编码" FROM std13_bill')}
have = {str(r[0])[:9] for r in cur.execute("SELECT 项目编码 FROM std13_bill_std")}
new = {c: n for c, n in codes.items() if c not in std and c not in have}
cur.executemany("INSERT OR IGNORE INTO std13_bill_std VALUES (?,?,?)",
                [(c, n, "GB50858-2013 OCR") for c, n in sorted(new.items())])
con.commit()
total = cur.execute("SELECT COUNT(*) FROM std13_bill_std").fetchone()[0]
con.close()
print(f"抽到园林类编码 {len(codes)} 个；已在 std13_bill {len([c for c in codes if c in std])} 个；"
      f"本次补入 {len(new)} 个；std13_bill_std 合计 {total}")
for c, n in sorted(new.items())[:8]:
    print("  ", c, n[:20])
