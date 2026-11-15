# -*- coding: utf-8 -*-
"""回源：梧桐大道附属 审核书版【人材机2】原始列位，对综合工日/铜芯电缆看 预算价/送审市场价。"""
from openpyxl import load_workbook

P = (r"D:\dsh\计价软件\samples\白改黑\1、高新区航空小镇基础设施一期工程设计采购施工总承包工程"
     r"（白改黑道路及梧桐大道附属）工程（审核书）\高新区航空小镇基础设施一期工程设计采购施工总承包工程"
     r"（白改黑道路及梧桐大道附属）工程\梧桐大道附属\梧桐大道附属.xlsx")

wb = load_workbook(P, data_only=True)
sn = [s for s in wb.sheetnames if "人材机" in s][0]
ws = wb[sn]
print("sheet:", sn, ws.max_row, ws.max_column)
print("== 表头 1-5 行")
for i in range(1, 6):
    row = [("" if v is None else str(v)) for v in next(ws.iter_rows(min_row=i, max_row=i, values_only=True))]
    print("  r%d | %s" % (i, " | ".join(row[:17])))

print("")
print("== 找 综合工日 / 铜芯电缆 行")
for i, row in enumerate(ws.iter_rows(values_only=True), 1):
    cells = [("" if v is None else str(v)) for v in row]
    joined = " ".join(cells)
    if "综合工日" in joined or "铜芯电缆 240" in joined or "铜芯电缆 120" in joined:
        print("  r%-4d" % i)
        for j, v in enumerate(cells[:17]):
            print("      col%-2d %r" % (j, v))
