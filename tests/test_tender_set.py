# -*- coding: utf-8 -*-
"""成套报表：表号齐全、A4 排版、金额两位小数、缺源如实标注。"""
import os

import openpyxl
import pytest

from tools.reports.tender_set import build

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "out", "demo_project")


@pytest.mark.skipif(not os.path.isdir(DEMO), reason="缺演示工程")
def test_tender_set_sheets_and_layout(tmp_path):
    out = tmp_path / "成套报表.xlsx"
    build(DEMO, str(out), file_no="测〔2026〕001号")
    wb = openpyxl.load_workbook(str(out))
    names = wb.sheetnames
    for key in ("表-01", "表-02", "表-03", "表-04", "表-05", "表-06", "表-08", "表-09", "表-15"):
        assert any(n.startswith(key) for n in names), key

    t06 = next(wb[n] for n in names if n.startswith("表-06"))
    assert t06.page_setup.orientation == "landscape"
    assert t06.print_title_rows.replace("$", "") == "2:2"
    # 金额列两位小数
    money_cell = t06.cell(row=3, column=7)
    assert money_cell.number_format == "#,##0.00"
    # 表-07 若生成，应有清单行与其下定额行
    t07 = [wb[n] for n in names if n.startswith("表-07")]
    if t07:
        ws = t07[0]
        assert ws.max_row >= 3
        assert ws.cell(row=3, column=2).value


@pytest.mark.skipif(not os.path.isdir(DEMO), reason="缺演示工程")
def test_tender_set_honest_about_missing_fee(tmp_path):
    out = tmp_path / "成套报表.xlsx"
    build(DEMO, str(out))
    wb = openpyxl.load_workbook(str(out))
    t05 = next(wb[n] for n in wb.sheetnames if n.startswith("表-05"))
    values = [str(c.value) for row in t05.iter_rows(min_row=3) for c in row if c.value is not None]
    joined = " ".join(values)
    # 要么给出合计金额，要么明确写缺源，不能出现空白合计
    assert ("缺源" in joined) or any(v.replace(".", "").isdigit() for v in values)
