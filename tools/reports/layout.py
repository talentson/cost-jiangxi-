# -*- coding: utf-8 -*-
"""成套报表排版层：统一 A4 纸型、宋体字号、表头重复、边框、页脚页码。

用法（对已生成的工作簿统一套版）：
    from tools.reports.layout import apply_book_layout
    apply_book_layout(wb, project_name="合盛路", file_no="景审价〔2026〕001号")
"""
from __future__ import annotations

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

FONT = "宋体"
THIN = Side(style="thin", color="000000")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill("solid", fgColor="F2F2F2")

# 每类表默认纸向（清单计价常用：分析表与计价表横向）
LANDSCAPE_HINT = {
    "表-04": True, "表-08": False, "表-09": True, "表-11": False,
    "表-13": False, "表-03": False, "表-05": False, "表-06": False,
    "表-12": False, "表-07": False, "表-10": False,
}


def _auto_width(ws, min_w=8, max_w=48):
    for col in range(1, ws.max_column + 1):
        longest = min_w
        for row in range(1, min(ws.max_row, 400) + 1):
            v = ws.cell(row=row, column=col).value
            if v is None:
                continue
            s = str(v)
            # 中文按 2 个字符宽度估算
            w = sum(2 if ord(ch) > 127 else 1 for ch in s)
            longest = max(longest, min(w + 2, max_w))
        ws.column_dimensions[get_column_letter(col)].width = longest


def apply_sheet_layout(ws, *, title: str = "", header_row: int = 1,
                       landscape: bool | None = None, footer: str = "",
                       freeze: bool = True) -> None:
    """单表套版：纸型/边距/标题/表头/边框/页脚/冻行。"""
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    if landscape is None:
        landscape = LANDSCAPE_HINT.get((title or "").split(" ")[0], False)
    ws.page_setup.orientation = ("landscape" if landscape else "portrait")
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_margins.top = 2.5 / 2.54
    ws.page_margins.bottom = 2.0 / 2.54
    ws.page_margins.left = 2.5 / 2.54
    ws.page_margins.right = 2.0 / 2.54
    ws.page_margins.header = 1.5 / 2.54
    ws.page_margins.footer = 1.2 / 2.54
    ws.print_title_rows = "%d:%d" % (header_row, header_row)
    if freeze and header_row >= 1:
        ws.freeze_panes = "A%d" % (header_row + 1)

    # 标题行（第 1 行）：加粗 14、居中
    if title:
        c = ws.cell(row=1, column=1)
        if c.value in (None, ""):
            c.value = title
        for cell in ws[1]:
            cell.font = Font(name=FONT, size=14, bold=True)
            cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 28

    # 表头：加粗 9、浅底、居中
    for cell in ws[header_row]:
        if cell.value is None:
            continue
        cell.font = Font(name=FONT, size=9, bold=True)
        cell.fill = HEAD_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    # 正文：宋体 9；数字右对齐，文本左对齐
    for row in ws.iter_rows(min_row=header_row + 1, max_row=ws.max_row):
        for cell in row:
            if cell.value is None:
                cell.border = BOX
                continue
            cell.font = Font(name=FONT, size=9)
            if isinstance(cell.value, (int, float)):
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "#,##0.00"
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            cell.border = BOX
    for cell in ws[header_row]:
        cell.border = BOX

    # 页脚：工程名 + 页码
    ws.oddFooter.left.text = footer or ""
    ws.oddFooter.left.size = 9
    ws.oddFooter.left.font = FONT
    ws.oddFooter.right.text = "第 &P 页 共 &N 页"
    ws.oddFooter.right.size = 9
    ws.oddFooter.right.font = FONT
    _auto_width(ws)


def apply_book_layout(wb, project_name: str = "", file_no: str = "",
                      header_rows: dict | None = None) -> None:
    """整册套版：逐表按表号取表头行与纸向；footer 带工程名与文号。"""
    footer = " ".join(x for x in (project_name, file_no) if x)
    header_rows = header_rows or {}
    for ws in wb.worksheets:
        name = ws.title or ""
        key = name.split(" ")[0]
        # 兼容「表-04 分部分项…」与「表-04」两种命名
        title = name if key.startswith("表-") else name
        hdr = header_rows.get(key, 1)
        apply_sheet_layout(ws, title=title, header_row=hdr, footer=footer,
                           landscape=LANDSCAPE_HINT.get(key))
