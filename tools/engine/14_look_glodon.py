# -*- coding: utf-8 -*-
"""看广联达导出 Excel 的字段结构，供对账/导入字段映射。"""
import pathlib

import openpyxl

SRC = pathlib.Path(r"D:\审计业务\_分析工作\2026-停车场竣工图\_cad_out\审核_20261106\_selftest\广联达导出_合成样例_非真实工程数据.xlsx")
OUT = pathlib.Path(r"D:\dsh\计价软件\out\engine")
OUT.mkdir(parents=True, exist_ok=True)

wb = openpyxl.load_workbook(str(SRC), data_only=True)
lines = ["file: %s" % SRC, "sheets: %s" % wb.sheetnames]
for ws in wb.worksheets:
    lines.append("=" * 90)
    lines.append("SHEET %s dims=%s merged=%d" % (ws.title, ws.dimensions, len(ws.merged_cells.ranges)))
    for r in range(1, min(ws.max_row, 40) + 1):
        vals = []
        for c in range(1, min(ws.max_column, 20) + 1):
            v = ws.cell(row=r, column=c).value
            vals.append("" if v is None else str(v).replace("\n", "\\n")[:40])
        if any(vals):
            lines.append("R%-3d %s" % (r, " | ".join(vals)))
text = "\n".join(lines)
OUT.joinpath("glodon_export_structure.txt").write_text(text, encoding="utf-8")
print(text[:6000])
