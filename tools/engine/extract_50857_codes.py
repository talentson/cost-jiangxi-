# -*- coding: utf-8 -*-
"""GB50857-2013（市政计量规范）OCR → 抽 04* 编码，补进 std13_bill_std（不覆盖已有）。"""
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
OCR_DIR = r"D:/dsh/计价软件/samples/规范2013/ocr50857"
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"

txt = [f for f in os.listdir(OCR_DIR) if f.endswith(".ocr.txt")][0]
text = open(os.path.join(OCR_DIR, txt), encoding="utf-8").read()
text = re.sub(r"\n?===== page \d+ =====\n?", "\n", text)

BAD = ("按设计图示", "以", "说明", "度")
codes = {}
for m in re.finditer(r"(?<!\d)(\d{9})\s*([\u4e00-\u9fa5A-Za-z][^\n]{0,24})", text):
    code, name = m.group(1), m.group(2).strip("丨| ")
    if not code.startswith("04"):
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
                [(c, n, "GB50857-2013 OCR") for c, n in sorted(new.items())])
con.commit()
total_std = cur.execute("SELECT COUNT(*) FROM std13_bill_std").fetchone()[0]
con.close()
print(f"OCR 抽到 04* 编码 {len(codes)} 个；本地 std13_bill 已有 "
      f"{len([c for c in codes if c in std])} 个；本次补入 {len(new)} 个；std13_bill_std 合计 {total_std}")
for c, n in sorted(new.items())[:10]:
    print("  ", c, n[:24])
