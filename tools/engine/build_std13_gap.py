# -*- coding: utf-8 -*-
"""把 GB50854-2013 抽到的编码补成 std13_bill_std（只补 std13_bill 缺的，不动原表）。"""
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
OCR_DIR = r"D:\dsh\计价软件\samples\规范2013\ocr50854"
DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"
txt = [f for f in os.listdir(OCR_DIR) if f.endswith(".ocr.txt")][0]
text = open(os.path.join(OCR_DIR, txt), encoding="utf-8").read()
text = re.sub(r"\n?===== page \d+ =====\n?", "\n", text)

codes = {}
for m in re.finditer(r"(?<!\d)(\d{9})\s*([\u4e00-\u9fa5A-Za-z][^\n]{0,24})", text):
    code, name = m.group(1), m.group(2).strip("丨| ")
    if code.startswith(("01", "02")):
        codes.setdefault(code, name)

con = sqlite3.connect(DB)
cur = con.cursor()
std = {r[0][:9] for r in cur.execute('SELECT "项目编码" FROM std13_bill')}
bad = ("按设计图示", "以", "度", "说明")
missing = {c: (n if (len(n) > 1 and not n.startswith(bad)) else "")
           for c, n in codes.items() if c not in std}
cur.execute("DROP TABLE IF EXISTS std13_bill_std")
cur.execute("CREATE TABLE std13_bill_std(项目编码 TEXT PRIMARY KEY, 项目名称 TEXT, 来源 TEXT)")
cur.executemany("INSERT INTO std13_bill_std VALUES (?,?,?)",
                [(c, n, "GB50854-2013 OCR") for c, n in sorted(missing.items())])
con.commit()
print(f"规范抽到 {len(codes)} 个编码，本地缺 {len(missing)} 个，已写入 std13_bill_std")
for c, n in sorted(missing.items())[:15]:
    print("  ", c, n[:24])
con.close()
