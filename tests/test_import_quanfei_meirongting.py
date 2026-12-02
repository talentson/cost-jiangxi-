# -*- coding: utf-8 -*-
"""全费表-08 导入：认出全费用综合单价/合价，并对账汽车美容厅三个单位工程。

阶段 1 只验清单列名与表-08 金额，不改取费公式。
"""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from tools.import_.gccp_xlsx import HEADER_ALIASES, load_workbook_project, read_bill_rows

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "samples" / "GBQ样本" / "景德镇市二手车交易市场项目(0)" / "汽车美容厅"

# 表-08 全费-清单 源单元格（独立从样例工作簿读出，不以导入结果为据）。
CASES = [
    pytest.param(
        "建筑",
        BASE / "汽车美容厅-建筑" / "汽车美容厅-建筑.xlsx",
        35,
        Decimal("505767.64"),
        ("010101001005", Decimal("488.91"), Decimal("1.66"), Decimal("811.59")),
        ("011703001005", Decimal("301.7"), Decimal("19.54"), Decimal("5895.22")),
        id="jianzhu",
    ),
    pytest.param(
        "装饰",
        BASE / "汽车美容厅-装饰" / "汽车美容厅-装饰.xlsx",
        10,
        Decimal("103511.96"),
        ("010103002006", Decimal("97.44"), Decimal("15.69"), Decimal("1528.83")),
        ("011201001011", Decimal("315.96"), Decimal("19.43"), Decimal("6139.10")),
        id="zhuangshi",
    ),
    pytest.param(
        "安装",
        BASE / "汽车美容厅-安装" / "汽车美容厅-安装.xlsx",
        32,
        Decimal("21228.93"),
        ("030404017036", Decimal("1"), Decimal("2244.75"), Decimal("2244.75")),
        ("031301017003", Decimal("1"), Decimal("224.71"), Decimal("224.71")),
        id="anzhuang",
    ),
]


def _bills(project):
    return [b for u in project.units for s in u.sections for b in s.bills]


def test_header_aliases_recognize_quanfei_names():
    assert "全费用综合单价" in HEADER_ALIASES["综合单价"]
    assert "全费综合单价" in HEADER_ALIASES["综合单价"]
    assert "全费用综合合价" in HEADER_ALIASES["综合合价"]
    assert "全费综合合价" in HEADER_ALIASES["综合合价"]
    # 精确匹配：不要把「金额（元）」当成合价列（其下才挂单价/合价）。
    assert "金额（元）" not in HEADER_ALIASES["综合合价"]


def test_read_bill_rows_maps_quanfei_unit_price_and_amount():
    rows = [
        ("分部分项工程和单价措施项目清单与计价表",),
        ("工程名称：测试单位", None, None, None, "标段：", None, None, None, "第 1 页"),
        ("序号", "项目编码", "项目名称", "项目特征描述", None, "计量单位", "工程量", "金额（元）"),
        (None, None, None, None, None, None, None, "全费用综合单价", None, "全费用综合合价", "其中：暂估价"),
        (None, "1", "土石方工程", None, None, None, None, None, None, Decimal("811.59")),
        (1, "010101001005", "平整场地", "1.机械平整场地。", None, "m2", Decimal("488.91"), Decimal("1.66"), None, Decimal("811.59")),
        (None, None, "合    计", None, None, None, None, None, None, Decimal("811.59")),
    ]
    sections = read_bill_rows(rows)
    bills = [b for s in sections for b in s.bills]
    assert len(bills) == 1
    assert bills[0].code == "010101001005"
    assert bills[0].qty == Decimal("488.91")
    assert bills[0].price == Decimal("1.66")
    assert bills[0].amount == Decimal("811.59")


@pytest.mark.parametrize("label, path, count, total, first, last", CASES)
def test_meirongting_quanfei_bill_import(label, path, count, total, first, last):
    assert path.is_file(), f"缺少样例：{path}"
    project = load_workbook_project(str(path))
    assert len(project.units) == 1
    sheet = project.units[0].name
    assert "全费-清单" in sheet
    assert "含子目" not in sheet

    bills = _bills(project)
    assert len(bills) == count, f"{label} 清单行数应为 {count}，实际 {len(bills)}"
    assert project.total() == total, f"{label} 合计应为 {total}，实际 {project.total()}"

    by_code = {b.code: b for b in bills}
    for code, qty, price, amount in (first, last):
        bill = by_code[code]
        assert bill.qty == qty, f"{label} {code} 工程量"
        assert bill.price == price, f"{label} {code} 全费用综合单价"
        assert bill.amount == amount, f"{label} {code} 全费用综合合价"
    assert all(b.price != 0 or b.amount != 0 for b in bills)
