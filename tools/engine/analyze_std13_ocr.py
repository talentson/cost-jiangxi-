# -*- coding: utf-8 -*-
"""从 GB50500-2013 OCR 文本抽清单编码与条款号，和本地 std13_bill 比对。"""
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
TXT = r"D:\dsh\计价软件\samples\规范2013\ocr\GB50500-2013 建设工程工程量清单计价规范.ocr.txt"
text = open(TXT, encoding="utf-8").read()

# 清单编码：9 位数字（OCR 可能夹杂空格）
codes = set()
for m in re.finditer(r"(?<!\d)(\d{9})(?!\d)", text.replace(" ", "")):
    codes.add(m.group(1))
# 条款号：如 4.2.1 / 9.13.6
clauses = set(re.findall(r"(?<!\d)(\d{1,2}\.\d{1,2}\.\d{1,2})(?!\d)", text))

con = sqlite3.connect(r"file:D:\dsh\计价软件\out\sjms_quota.sqlite?mode=ro", uri=True)
std = {r[0][:9] for r in con.execute('SELECT "项目编码" FROM std13_bill')}
con.close()

print(f"OCR 文本 {len(text)} 字符")
print(f"抽到 9 位编码 {len(codes)} 个；抽到条款号 {len(clauses)} 条（形如 x.y.z）")
print(f"与 std13_bill（{len(std)} 条）交集 {len(codes & std)} 个")
print("条款号示例：", sorted(clauses)[:8])
# 附录 A 房建编码 0101xx 抽样
a = sorted(c for c in codes if c.startswith("0101"))[:8]
print("房建 0101 编码示例：", a)
