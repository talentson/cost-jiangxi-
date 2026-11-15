# -*- coding: utf-8 -*-
"""探查一条路的审核书 xlsx：sheet 名、每表表头、列位置、分页/小计特征。"""
import os
from openpyxl import load_workbook

P = r"D:\dsh\计价软件\samples\白改黑\1、高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核书）\高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程\合盛路\合盛路.xlsx"

wb = load_workbook(P, data_only=True)
print("sheet 数:", len(wb.sheetnames))
for sn in wb.sheetnames:
    ws = wb[sn]
    print("")
    print("=" * 96)
    print("## sheet=[%s] dims=%s max_row=%d max_col=%d" % (sn, ws.dimensions, ws.max_row, ws.max_column))
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 45), values_only=True), 1):
        cells = [("" if v is None else str(v)) for v in row]
        while cells and cells[-1] == "":
            cells.pop()
        if not cells:
            continue
        print("  %3d | %s" % (i, " | ".join(c[:40] for c in cells)))
