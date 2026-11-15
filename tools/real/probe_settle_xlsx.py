# -*- coding: utf-8 -*-
"""探查「结算审核」版合盛路：sheet 名与各表表头（Chief 的 58 条/表-09 应出自这套）。"""
from openpyxl import load_workbook

P = (r"D:\dsh\计价软件\samples\白改黑\高新区航空小镇基础设施一期工程（结算审核）"
     r"\白改黑道路及梧桐大道附属\合盛路\合盛路.xlsx")
wb = load_workbook(P, data_only=True)
print("sheets:", wb.sheetnames)
for sn in wb.sheetnames:
    ws = wb[sn]
    print("")
    print("=" * 88)
    print("## [%s] %dx%d" % (sn, ws.max_row, ws.max_column))
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 14), values_only=True), 1):
        c = [("" if v is None else str(v)) for v in row]
        while c and c[-1] == "":
            c.pop()
        if not c:
            continue
        print("  %3d | %s" % (i, " | ".join(x[:32] for x in c)))
