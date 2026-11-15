# -*- coding: utf-8 -*-
r"""P1-1 报表模板生成（openpyxl）：把 20_calc.py 的逐步留痕做成「费用汇总表」模板。

模板里放 {{锚点}}，由 23_fill_report.py 用 UNO 填数；模板本身不含任何计算结果。
必须用 venv 跑（自带 python 无 openpyxl）：
  & 'D:\工作\audit\.venv\Scripts\python.exe' tools\engine\22_make_report_template.py
产物：out\engine\report\单位工程费用汇总_模板.xlsx（再由 soffice --convert-to ods）
"""
import pathlib
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter

BASE = pathlib.Path(__file__).resolve().parent.parent.parent
OUTDIR = BASE / "out" / "engine" / "report"
MAX_ROWS = 45

THIN = Side(style="thin", color="999999")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    out = OUTDIR / "单位工程费用汇总_模板.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "费用汇总"

    def put(addr, text, font=None, align=None, box=False, fmt=None):
        c = ws[addr]
        c.value = text
        if font:
            c.font = font
        if align:
            c.alignment = align
        if box:
            c.border = BOX
        if fmt:
            c.number_format = fmt

    put("A1", "江西省工程计价（本地自用）— 单位工程费用汇总", Font(bold=True, size=14))
    ws.merge_cells("A1:G1")
    ws["A1"].alignment = CENTER

    put("A2", "工程名称：", Font(bold=True))
    put("B2", "{{project_name}}")
    ws.merge_cells("B2:C2")
    put("D2", "计价模式：", Font(bold=True))
    put("E2", "{{mode}}")
    ws.merge_cells("E2:G2")

    put("A3", "计税方式：", Font(bold=True))
    put("B3", "{{tax_mode}}")
    put("D3", "费率集：", Font(bold=True))
    put("E3", "{{rate_set}}")
    ws.merge_cells("E3:G3")

    heads = ["序号", "费用名称", "计费基础说明", "计费基数", "费率(%)", "金额(元)", "算式/留痕"]
    for i, h in enumerate(heads, start=1):
        put("%s5" % get_column_letter(i), h, Font(bold=True), CENTER, True)

    for i in range(MAX_ROWS):
        r = 6 + i
        for col, fmt in (("A", None), ("B", None), ("C", None), ("D", "#,##0.00"),
                         ("E", "0.00"), ("F", "#,##0.00"), ("G", None)):
            c = ws["%s%d" % (col, r)]
            c.border = BOX
            if col in ("A", "D", "E", "F"):
                c.alignment = CENTER
            else:
                c.alignment = LEFT
            if fmt:
                c.number_format = fmt
        put("A%d" % r, "{{r%d_no}}" % i)
        put("B%d" % r, "{{r%d_name}}" % i)
        put("C%d" % r, "{{r%d_basis}}" % i)
        put("D%d" % r, None)
        put("E%d" % r, None)
        put("F%d" % r, None)
        put("G%d" % r, "{{r%d_formula}}" % i)

    tail = 6 + MAX_ROWS + 1
    put("A%d" % tail, "Calc 复算校验（LibreOffice 自己算，不用 Python 结果）", Font(bold=True))
    ws.merge_cells("A%d:C%d" % (tail, tail))
    put("A%d" % (tail + 1), "① 税金 = ROUND(基数×税率%;2) 差额", None, LEFT, True)
    ws.merge_cells("A%d:C%d" % (tail + 1, tail + 1))
    put("F%d" % (tail + 1), None, None, CENTER, True, "#,##0.00")
    put("A%d" % (tail + 2), "② 总造价 = 税前 + 税金 差额", None, LEFT, True)
    ws.merge_cells("A%d:C%d" % (tail + 2, tail + 2))
    put("F%d" % (tail + 2), None, None, CENTER, True, "#,##0.00")


    widths = {"A": 8, "B": 30, "C": 44, "D": 14, "E": 9, "F": 16, "G": 46}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w

    # 打印：A4 纵向、按页宽缩放，避免金额列被挤出纸张
    ws.page_setup.orientation = "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_options.horizontalCentered = True

    wb.save(str(out))
    print("REPORT_TEMPLATE_XLSX", out, out.stat().st_size, "MAX_ROWS", MAX_ROWS,
          "tail", tail)
    return 0


if __name__ == "__main__":
    sys.exit(main())
