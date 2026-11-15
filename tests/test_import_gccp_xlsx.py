import re
# -*- coding: utf-8 -*-
"""表-08 导入：清单行、分部行、金额闭合。"""
from decimal import Decimal

from tools.import_.gccp_xlsx import load_workbook_project

SAMPLE = (
    r"samples\白改黑\高新区航空小镇基础设施一期工程（结算审核）\白改黑道路及梧桐大道附属"
    r"\合盛路\合盛路.xlsx"
)
# 表-04「分部分项工程量清单计价合计」
EXPECTED_BOQ_TOTAL = Decimal("9083195.18")


def test_reads_bill_rows_and_skips_section_subtotals():
    project = load_workbook_project(SAMPLE)
    bills = [b for u in project.units for s in u.sections for b in s.bills]
    assert len(bills) > 50, f"清单行太少：{len(bills)}"
    # 编码允许三类：9 位 / 12 位数字，以及补充清单（如 04B001）
    assert all(re.fullmatch(r"\d{9}|\d{12}|\d{2}[A-Z]\d{3}", b.code) for b in bills), "混入了分部/小计行"


def test_bill_total_matches_table_04():
    project = load_workbook_project(SAMPLE)
    diff = abs(project.total() - EXPECTED_BOQ_TOTAL)
    assert diff <= Decimal("0.05"), f"合计与表-04 不符：{project.total()} vs {EXPECTED_BOQ_TOTAL}（差 {diff}）"


def test_bill_keeps_unit_qty_price():
    project = load_workbook_project(SAMPLE)
    bills = [b for u in project.units for s in u.sections for b in s.bills]
    first = bills[0]
    assert first.unit, "计量单位为空"
    assert first.qty > 0, f"工程量为 0：{first.code}"
    assert first.price > 0, f"综合单价为 0：{first.code}"
