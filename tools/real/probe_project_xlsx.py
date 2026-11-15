# -*- coding: utf-8 -*-
"""探查项目级工作簿（表-09 人材机价差在哪）与 增减分析。"""
from openpyxl import load_workbook

P = (r"D:\dsh\计价软件\samples\白改黑\高新区航空小镇基础设施一期工程（结算审核）"
     r"\高新区航空小镇基础设施一期工程（审核）.xlsx")
wb = load_workbook(P, data_only=True)
print("sheets:", wb.sheetnames)
for sn in wb.sheetnames:
    ws = wb[sn]
    print("")
    print("=" * 86)
    print("## [%s] %dx%d" % (sn, ws.max_row, ws.max_column))
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 12), values_only=True), 1):
        c = [("" if v is None else str(v)) for v in row]
        while c and c[-1] == "":
            c.pop()
        if not c:
            continue
        print("  %3d | %s" % (i, " | ".join(x[:30] for x in c)))
