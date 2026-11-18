# -*- coding: utf-8 -*-
"""GB50854-2013（房建计量规范）OCR → 抽 9 位清单编码与名称，和 std13_bill 比对。"""
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
OCR_DIR = r"D:\dsh\计价软件\samples\规范2013\ocr50854"
txts = [f for f in os.listdir(OCR_DIR) if f.endswith(".ocr.txt")]
if not txts:
    print("没有 OCR 文本，先跑 ocr_pdf.py")
    raise SystemExit(2)
text = open(os.path.join(OCR_DIR, txts[0]), encoding="utf-8").read()
text = re.sub(r"\n?===== page \d+ =====\n?", "\n", text)
flat = text.replace(" ", "")

# 表格行常见形式：010101001 平整场地 m2
codes = {}
for m in re.finditer(r"(?<!\d)(\d{9})\s*([\u4e00-\u9fa5A-Za-z][^\n]{0,24})", text):
    code, name = m.group(1), m.group(2).strip()
    if code.startswith(("01", "02")) and code not in codes:
        codes[code] = name

con = sqlite3.connect(r"file:D:\dsh\计价软件\out\sjms_quota.sqlite?mode=ro", uri=True)
std = {r[0][:9] for r in con.execute('SELECT "项目编码" FROM std13_bill')}
con.close()

both = codes.keys() & std
print(f"OCR 字符 {len(text)}；抽到房建/装饰 9 位编码 {len(codes)} 个；与 std13_bill 交集 {len(both)} 个")
print("示例：", list(codes.items())[:6])

md = ["# GB50854-2013 房建计量规范 编码抽取（OCR 自动生成）", "",
      f"- 来源：`{os.path.join(OCR_DIR, txts[0])}`",
      f"- 抽到编码 {len(codes)} 个，本地 std13_bill 已覆盖 {len(both)} 个", "",
      "| 编码 | 名称（OCR 原文） | 本地库已有 |", "|---|---|---|"]
for c in sorted(codes):
    md.append("| %s | %s | %s |" % (c, codes[c][:24], "是" if c in std else "否"))
open(r"D:\dsh\计价软件\docs\reference\GB50854_编码表.md", "w", encoding="utf-8").write("\n".join(md))
print("写出 docs/reference/GB50854_编码表.md")
