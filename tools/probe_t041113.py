# -*- coding: utf-8 -*-
import openpyxl
X = r"D:\dsh\计价软件\samples\白改黑\高新区航空小镇基础设施一期工程（结算审核）\白改黑道路及梧桐大道附属\合盛路\合盛路.xlsx"
wb = openpyxl.load_workbook(X, data_only=True, read_only=True)
for title in wb.sheetnames:
    if title.startswith(("表-04", "表-11", "表-13")):
        ws = wb[title]
        print("##", title)
        for row in ws.iter_rows(values_only=True):
            cells = [c for c in row if c not in (None, "")]
            if cells:
                print("   ", cells)
        print()
wb.close()
