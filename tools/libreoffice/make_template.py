# -*- coding: utf-8 -*-
"""生成 ODS 报表模板：tools/libreoffice/template/单位工程汇总表模板.ods

模板结构（两张表，A4 纵向，打印区域按列宽配平）
  汇总表   ：标题 / 工程信息（合并区）/ 费用汇总 6 行（含计算式留痕列）/ 说明
  清单明细 ：分部分项清单 5 行 + 合计行

占位符约定：单元格内容里的 {{键名}} 由 fill_and_export.py 扫描替换；
数字型键写入数值并套 "#,##0.00" 格式，其余按文本写入。

用法（任意解释器；lo_uno 会自动切到 LibreOffice 自带 Python）：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\libreoffice\\make_template.py
"""

import hashlib
import os
import sys

import lo_uno
import uno

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_DIR = os.path.join(HERE, "template")
TEMPLATE_PATH = os.path.join(TEMPLATE_DIR, "单位工程汇总表模板.ods")

# 外部 Python 下不能 import com.sun.star.awt.FontWeight，直接用常量值 150 = BOLD
BOLD = 150.0
GREY = 0x606060


def _border():
    """边框线结构：外部 Python 只有连上 soffice 后才解析得到该类型，失败则不画框。"""
    try:
        line = uno.createUnoStruct("com.sun.star.table.BorderLine2")
    except Exception:
        return None
    line.Color = 0x808080
    line.LineStyle = 0  # SOLID
    line.LineWidth = 18
    line.OuterLineWidth = 18
    line.InnerLineWidth = 0
    return line


def _style_cell(cell, bold=False, size=10.5, bg=None, align=None, borders=False):
    if bold:
        cell.CharWeight = BOLD
        cell.CharWeightAsian = BOLD
    cell.CharHeight = float(size)
    cell.CharHeightAsian = float(size)
    if bg is not None:
        cell.CellBackColor = bg
    if align is not None:
        cell.HoriJustify = align
    if borders:
        try:
            b = _border()
            if b is not None:
                cell.TopBorder, cell.BottomBorder = b, b
                cell.LeftBorder, cell.RightBorder = b, b
        except Exception:
            pass


def _column_widths(sheet, widths):
    cols = sheet.getColumns()
    for i, w in enumerate(widths):
        cols.getByIndex(i).Width = w


def _cell(sheet, col, row0):
    return sheet.getCellByPosition(col, row0)


def _merge_style(sheet, rng_addr, text, bold=False, size=10.5, bg=None,
                 align=None, borders=False):
    rng = sheet.getCellRangeByName(rng_addr)
    try:
        rng.merge(True)
    except Exception:
        pass
    anchor = rng_addr.split(":")[0]
    letters = "".join(ch for ch in anchor if ch.isalpha())
    digits = "".join(ch for ch in anchor if ch.isdigit())
    col = 0
    for ch in letters.upper():
        col = col * 26 + (ord(ch) - ord("A") + 1)
    cell = sheet.getCellByPosition(col - 1, int(digits) - 1)
    cell.String = text
    _style_cell(cell, bold=bold, size=size, bg=bg, align=align, borders=borders)
    return cell


def _page(doc, sheet):
    """A4 纵向、窄边距、按页宽缩放（避免列被挤出打印区）。"""
    try:
        ps = doc.StyleFamilies.getByName("PageStyles").getByName(sheet.PageStyle)
        ps.Width, ps.Height = 21000, 29700      # 1/100 mm：A4 纵向
        ps.IsLandscape = False
        ps.LeftMargin = ps.RightMargin = 1200
        ps.TopMargin = ps.BottomMargin = 1400
        ps.ScaleToPagesX = 1                     # 页宽缩放到 1 页
        ps.ScaleToPagesY = 0
    except Exception:
        pass


def build_summary(doc):
    sheets = doc.getSheets()
    fz = sheets.getByIndex(0)
    fz.Name = "汇总表"
    # 列宽合计 132 mm，A4 纵向去掉 24mm 边距后约 186mm，留有富余
    _column_widths(fz, [1600, 4000, 4100, 3500])

    _merge_style(fz, "A1:D1", "单位工程造价汇总表（江西 2017 定额／GB50500 清单计价）",
                 bold=True, size=14, align=2)
    fz.getRows().getByIndex(0).Height = 1100

    # 工程信息：标签列 A，值用合并区铺开，避免长文字溢出
    _merge_style(fz, "A2:A2", "工程名称", bold=True)
    _merge_style(fz, "B2:D2", "{{工程名称}}")
    _merge_style(fz, "A3:A3", "标段", bold=True)
    _merge_style(fz, "B3:B3", "{{标段}}")
    _merge_style(fz, "C3:C3", "专业", bold=True)
    _merge_style(fz, "D3:D3", "{{专业}}")
    _merge_style(fz, "A4:A4", "编制日期", bold=True)
    _merge_style(fz, "B4:D4", "{{编制日期}}")

    headers = ["序号", "费用名称", "计算式（留痕）", "金额（元）"]
    for c, text in enumerate(headers):
        cell = _cell(fz, c, 5)
        cell.String = text
        _style_cell(cell, bold=True, bg=0xE8EEF7, align=1, borders=True)
    fz.getRows().getByIndex(5).Height = 800

    rows = [
        ("1", "分部分项工程费", "Σ 清单合价（明细表合计）", "{{分部分项工程费}}"),
        ("2", "措施项目费", "Σ 单价措施 + Σ 总价措施", "{{措施项目费}}"),
        ("3", "其他项目费", "暂列金额+暂估价+计日工+总包服务费", "{{其他项目费}}"),
        ("4", "规费", "(1+2+3) × 规费费率", "{{规费}}"),
        ("5", "税金", "(1+2+3+4) × 增值税率 9%", "{{税金}}"),
        ("", "含税工程造价", "1+2+3+4+5", "{{含税工程造价}}"),
    ]
    for i, (no, name, formula, ph) in enumerate(rows):
        r0 = 6 + i
        bold = (name == "含税工程造价")
        bg = 0xF5F5F5 if bold else None
        for c, text in enumerate([no, name, formula, ph]):
            cell = _cell(fz, c, r0)
            cell.String = text
            _style_cell(cell, bold=bold, bg=bg, borders=True,
                        align=(1 if c == 0 else (3 if c == 3 else None)))
            if c == 2:  # 计算式列：窄列放长文本，开自动换行
                try:
                    cell.IsTextWrapped = True
                except Exception:
                    pass
        try:
            _cell(fz, 2, r0).CharColor = GREY
        except Exception:
            pass
        fz.getRows().getByIndex(r0).Height = 900

    note = _merge_style(
        fz, "A13:D13",
        "注：本表由 tools/libreoffice/fill_and_export.py 经 UNO 读取本模板填充生成；"
        "金额口径与留痕字段见 D:\\dsh\\计价软件\\02-计算引擎规格.md。", size=9)
    try:
        note.IsTextWrapped = True
    except Exception:
        pass
    fz.getRows().getByIndex(12).Height = 1500
    _merge_style(fz, "A14:D14", "生成时间：{{生成时间}}", size=9)
    _page(doc, fz)
    return note


def build_detail(doc):
    sheets = doc.getSheets()
    sheets.insertNewByName("清单明细", 1)
    mx = sheets.getByName("清单明细")
    # 列宽合计 164 mm，A4 纵向可容纳
    _column_widths(mx, [900, 2800, 4600, 1300, 1600, 2400, 2400])

    _merge_style(mx, "A1:G1", "分部分项工程量清单与计价表（PoC 合成样例，非真实工程数据）",
                 bold=True, size=13, align=2)
    mx.getRows().getByIndex(0).Height = 1000

    headers = ["序号", "项目编码", "项目名称", "计量单位",
               "工程量", "综合单价（元）", "合价（元）"]
    for c, text in enumerate(headers):
        cell = _cell(mx, c, 2)
        cell.String = text
        _style_cell(cell, bold=True, bg=0xE8EEF7, align=1, borders=True)
        try:
            cell.IsTextWrapped = True
        except Exception:
            pass
    mx.getRows().getByIndex(2).Height = 900

    for r0 in range(3, 8):  # 5 行数据位（数据由脚本按行写入）
        for c in range(7):
            cell = _cell(mx, c, r0)
            _style_cell(cell, size=10, borders=True,
                        align=(1 if c in (0, 3) else (3 if c in (4, 5, 6) else None)))
            if c == 2:  # 项目名称列：长名称自动换行
                try:
                    cell.IsTextWrapped = True
                except Exception:
                    pass
        mx.getRows().getByIndex(r0).Height = 800

    _merge_style(mx, "A9:B9", "合计", bold=True, bg=0xF5F5F5, align=2, borders=True)
    g9 = _cell(mx, 6, 8)
    g9.String = "{{清单合价合计}}"
    _style_cell(g9, bold=True, bg=0xF5F5F5, align=3, borders=True)
    mx.getRows().getByIndex(8).Height = 700
    _page(doc, mx)


def build(doc):
    build_summary(doc)
    build_detail(doc)
    return doc


def main():
    os.makedirs(TEMPLATE_DIR, exist_ok=True)
    with lo_uno.LoSession(log=os.path.join(lo_uno.TEMP_DIR,
                                           "soffice_make_template.log")) as sess:
        doc = sess.desktop.loadComponentFromURL(
            "private:factory/scalc", "_blank", 0,
            (lo_uno.prop("Hidden", True),))
        build(doc)
        doc.storeToURL(lo_uno.file_url(TEMPLATE_PATH),
                       (lo_uno.prop("FilterName", "calc8"),
                        lo_uno.prop("Overwrite", True)))
        doc.close(True)

    raw = open(TEMPLATE_PATH, "rb").read()
    print("TEMPLATE=%s" % TEMPLATE_PATH)
    print("SIZE=%d" % len(raw))
    print("SHA256=%s" % hashlib.sha256(raw).hexdigest())
    return 0


if __name__ == "__main__":
    sys.exit(main())
