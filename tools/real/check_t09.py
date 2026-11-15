# -*- coding: utf-8 -*-
"""表-09 行数/合计核对：非空材料编码行数、价差合价合计、与 125 行表的关系。"""
import sys
from decimal import Decimal
from openpyxl import load_workbook
sys.path.insert(0, r"D:\dsh\计价软件\tools\real")
import build_real_dataset as B

P = (r"D:\dsh\计价软件\samples\白改黑\高新区航空小镇基础设施一期工程（结算审核）"
     r"\高新区航空小镇基础设施一期工程（审核）.xlsx")
wb = load_workbook(P, data_only=True)
ws = B.sheet(wb, "表-09")
print("max_row:", ws.max_row)
cnt_code, cnt_amt, total = 0, 0, Decimal(0)
for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
    c = B.cs(row)
    code = c[1] if len(c) > 1 else ""
    amt = B.num(c[10]) if len(c) > 10 else None
    if code.strip():
        cnt_code += 1
    if amt is not None:
        cnt_amt += 1
        total += amt
print("非空材料编码行:", cnt_code, " 有价差合价行:", cnt_amt, " 价差合价合计:", total)
rows = B.parse_t09(ws)
print("parse_t09 行数:", len(rows), " 合计:", sum((r["diff_amount"] or Decimal(0)) for r in rows))
cats = {}
for r in rows:
    cats[r["unit"]] = cats.get(r["unit"], 0) + 1
print("单位分布前 8:", sorted(cats.items(), key=lambda x: -x[1])[:8])
