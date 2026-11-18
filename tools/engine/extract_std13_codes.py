# -*- coding: utf-8 -*-
"""从 GB50500-2013 规范 PDF 抽「附录专业-章-节」编码表，并与本地 13 清单库比对覆盖。"""
import re
import sqlite3
import sys

sys.path.insert(0, r"D:\dsh\计价软件\_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
import fitz  # noqa: E402

PDF = r"D:\dsh\计价软件\samples\规范2013\GB50500-2013 建设工程工程量清单计价规范.pdf"
OUT_TXT = r"D:\dsh\计价软件\samples\规范2013\GB50500-2013.txt"
DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"

doc = fitz.open(PDF)
text = "\n".join(page.get_text("text") for page in doc)
open(OUT_TXT, "w", encoding="utf-8").write(text)
print("页数", doc.page_count, "字符", len(text))

# 形如 010101001 的 9 位编码行：取编码 + 名称
codes = {}
for m in re.finditer(r"(?m)^\s*(\d{9})\s+(\S[^\n]{0,30})", text):
    code, name = m.group(1), m.group(2).strip()
    codes.setdefault(code, name)
print("规范中抽到 9 位编码", len(codes))

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
db_codes = {r[0] for r in con.execute('SELECT "项目编码" FROM std13_bill')}
con.close()
both = len(set(codes) & {c[:9] for c in db_codes})
print("本地库 13 清单编码", len(db_codes), "与规范交集(前9位)", both)

lines = ["# GB50500-2013 编码抽取（自动生成）", "",
         f"- 来源：`{PDF}`", f"- 抽到 9 位编码：{len(codes)} 条", f"- 本地 std13_bill 覆盖：{both} 条重合", "",
         "| 编码 | 名称（PDF 原文首行） |", "|---|---|"]
for code in sorted(codes)[:400]:
    lines.append(f"| {code} | {codes[code][:30]} |")
open(r"D:\dsh\计价软件\docs\reference\规范2013_编码表.md", "w", encoding="utf-8").write("\n".join(lines))
print("写出 docs/reference/规范2013_编码表.md")
