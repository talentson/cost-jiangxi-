# -*- coding: utf-8 -*-
"""第一步：用 openpyxl 生成模板 xlsx（含 {{锚点}}），供 LibreOffice 转成 ODS 模板。

必须用 venv python（自带 python 无 openpyxl）：
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\12_make_template_xlsx.py
"""
import pathlib
import sys

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side
from openpyxl.utils import get_column_letter

BASE = pathlib.Path(__file__).resolve().parent.parent.parent
OUTDIR = BASE / "out" / "engine" / "lo"

HEAD = Font(bold=True)
TITLE = Font(bold=True, size=14)
THIN = Side(style="thin", color="999999")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center")


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    out = OUTDIR / "单位工程费汇总_模板.xlsx"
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
        return c

    put("A1", "江西省工程计价（本地自用）— 单位工程费用汇总", TITLE)
    ws.merge_cells("A1:F1")
    put("A2", "工程名称：")
    put("D2", "{{project_name}}")
    put("A3", "工程编码：")
    put("D3", "{{project_code}}")
    put("E3", "计价方式：")
    put("F3", "{{price_mode}}")

    heads = ["序号", "费用名称", "计费基础/说明", "费率(%)", "金额(元)", "留痕依据"]
    for i, h in enumerate(heads, start=1):
        put("%s5" % get_column_letter(i), h, HEAD, CENTER, True)

    rows = [
        ("1", "分部分项工程费", "{{base_fbfx}}", "", "{{amt_fbfx}}", "清单/定额子目合价合计"),
        ("2", "措施项目费", "{{base_cs}}", "", "{{amt_cs}}", "单价措施+总价措施"),
        ("3", "其他项目费", "{{base_qt}}", "", "{{amt_qt}}", "暂列/暂估/计日工/总承包服务"),
        ("4", "规费", "{{base_gf}}", "{{rate_gf}}", "{{amt_gf}}", "社保+公积金+排污"),
        ("5", "税金", "{{base_sj}}", "{{rate_sj}}", "{{amt_sj}}", "税前造价×税率"),
        ("6", "工程造价", "1+2+3+4+5", "", "{{amt_zj}}", "合计"),
        ("7", "单方造价(元/m2)", "建筑面积 {{area_m2}} m2", "", "{{amt_danfang}}", "6÷面积"),
    ]
    for r, row in enumerate(rows, start=6):
        for i, v in enumerate(row, start=1):
            put("%s%d" % (get_column_letter(i), r), v, None,
                CENTER if i in (1, 4) else None, True,
                "#,##0.00" if i == 5 else None)

    put("A14", "复算演示：工程量×综合单价", HEAD)
    put("D14", "工程量", HEAD, CENTER, True)
    put("E14", "综合单价", HEAD, CENTER, True)
    put("F14", "合价(公式)", HEAD, CENTER, True)
    put("D15", "{{qty}}", None, CENTER, True)
    put("E15", "{{unit_price}}", None, CENTER, True, "#,##0.00")
    put("F15", None, None, None, True, "#,##0.00")

    widths = {"A": 6, "B": 22, "C": 34, "D": 12, "E": 16, "F": 30}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w

    wb.save(str(out))
    print("TEMPLATE_XLSX", out, out.stat().st_size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
