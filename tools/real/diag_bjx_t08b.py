# -*- coding: utf-8 -*-
"""滨江西路 表-08 原始行 90-115 + 搜 041106001001。"""
import sys
sys.path.insert(0, r"D:\dsh\计价软件\tools\real")
from openpyxl import load_workbook
import build_real_dataset as B

P = (r"D:\dsh\计价软件\samples\白改黑\高新区航空小镇基础设施一期工程（结算审核）"
     r"\白改黑道路及梧桐大道附属\滨江西路\滨江西路.xlsx")
wb = load_workbook(P, data_only=True)
ws = B.sheet(wb, "表-08")
print("max_row:", ws.max_row)
for ri, row in enumerate(ws.iter_rows(min_row=85, max_row=ws.max_row, values_only=True), 85):
    c = B.cs(row)
    if not any(c):
        continue
    print("%3d | %s" % (ri, " | ".join(x[:26] for x in c)))
