# -*- coding: utf-8 -*-
"""全费表-03 构成导入：按清单编码挂到汽车美容厅清单行并对账。

阶段 2 只读入综合单价构成，不改取费公式，不把构成送入 fee_engine。
舍入规则（事先写明，不以测试通过后补）：构成八项按源表分位相加后，
与表-08 全费用综合单价之差视为分位舍入差，上限 0.02 元；超出则失败。
工程量 × 构成累计若与表-08 合价不等，按行列出缺口，不凑平。
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pytest

from tools.import_.gccp_xlsx import load_workbook_project, read_composition_rows
from tools.model.project import PriceComposition

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "samples" / "GBQ样本" / "景德镇市二手车交易市场项目(0)" / "汽车美容厅"
HESHENG = ROOT / "samples" / "白改黑" / "高新区航空小镇基础设施一期工程（结算审核）" / "白改黑道路及梧桐大道附属" / "合盛路" / "合盛路.xlsx"

FEN = Decimal("0.01")
MAX_COMPONENT_SUM_DELTA = Decimal("0.02")

# 源表-03 单元格（独立读出，不以导入结果为据）。顺序：人工/材料/机械/管理/利润/总价措施/规费/增值税
SPOTS = {
    "建筑": {
        "010101001005": (Decimal("0.08"), Decimal("0"), Decimal("1.21"), Decimal("0.02"), Decimal("0.01"), Decimal("0.01"), Decimal("0.19"), Decimal("0.14")),
        "011703001005": (Decimal("0"), Decimal("0"), Decimal("15.48"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("2.45"), Decimal("1.61")),
        "01B010": (Decimal("3.19"), Decimal("4.08"), Decimal("0.87"), Decimal("0.75"), Decimal("0.48"), Decimal("0.53"), Decimal("0.63"), Decimal("0.95")),
    },
    "装饰": {
        "010103002006": (Decimal("0.7"), Decimal("0"), Decimal("11.47"), Decimal("0.16"), Decimal("0.1"), Decimal("0.12"), Decimal("1.85"), Decimal("1.29")),
        "011201001011": (Decimal("8.37"), Decimal("6.01"), Decimal("0"), Decimal("0.86"), Decimal("0.58"), Decimal("1.12"), Decimal("0.88"), Decimal("1.6")),
    },
    "安装": {
        "030404017036": (Decimal("119.67"), Decimal("1875.91"), Decimal("0"), Decimal("16.74"), Decimal("12.44"), Decimal("17.14"), Decimal("17.5"), Decimal("185.35")),
        "031301017003": (Decimal("60.14"), Decimal("111.69"), Decimal("0"), Decimal("9"), Decimal("6.69"), Decimal("9.22"), Decimal("9.42"), Decimal("18.55")),
    },
}

CASES = [
    pytest.param("建筑", BASE / "汽车美容厅-建筑" / "汽车美容厅-建筑.xlsx", 35, Decimal("505767.64"), Decimal("8.67"), id="jianzhu"),
    pytest.param("装饰", BASE / "汽车美容厅-装饰" / "汽车美容厅-装饰.xlsx", 10, Decimal("103511.96"), Decimal("-4.87"), id="zhuangshi"),
    pytest.param("安装", BASE / "汽车美容厅-安装" / "汽车美容厅-安装.xlsx", 32, Decimal("21228.93"), Decimal("-2.14"), id="anzhuang"),
]


def _as_tuple(comp: PriceComposition) -> tuple[Decimal, ...]:
    return (comp.labor, comp.material, comp.machine, comp.overhead, comp.profit, comp.measure, comp.statutory, comp.vat)


def _bills(project):
    return [b for u in project.units for s in u.sections for b in s.bills]


def test_read_composition_rows_maps_eight_unit_components():
    rows = [
        ("分部分项工程和单价措施项目清单与计价表",),
        ("工程名称:测试单位",),
        ("序号", "项目编码", "项目名称", "项目特征描述", None, "单位", "工程量", "综合单价组成"),
        (None, None, None, None, None, None, None, "人工费", "材料费", "机械费", "管理费", "利润", None, "总价措施", "规费", "增值税"),
        (None, "1", "土石方工程"),
        (1, "010101001005", "平整场地", "1.机械平整场地。", None, "m2", Decimal("488.91"), Decimal("0.08"), None, Decimal("1.21"), Decimal("0.02"), Decimal("0.01"), None, Decimal("0.01"), Decimal("0.19"), Decimal("0.14")),
        (None, None, "土石方工程合计"),
        ("本页小计",),
    ]
    by_code = read_composition_rows(rows)
    assert list(by_code) == ["010101001005"]
    assert _as_tuple(by_code["010101001005"]) == (
        Decimal("0.08"), Decimal("0"), Decimal("1.21"), Decimal("0.02"),
        Decimal("0.01"), Decimal("0.01"), Decimal("0.19"), Decimal("0.14"),
    )
    assert by_code["010101001005"].total() == Decimal("1.66")


def test_hesheng_without_table03_leaves_composition_empty():
    if not HESHENG.is_file():
        pytest.skip("缺少合盛路样例")
    project = load_workbook_project(str(HESHENG))
    bills = _bills(project)
    assert bills
    assert all(b.composition is None for b in bills)


@pytest.mark.parametrize("label, path, count, total, gap_sum", CASES)
def test_meirongting_composition_aligns_and_reconciles(label, path, count, total, gap_sum):
    assert path.is_file(), f"缺少样例：{path}"
    project = load_workbook_project(str(path))
    bills = _bills(project)
    assert len(bills) == count
    assert project.total() == total
    assert all(b.composition is not None for b in bills)

    for code, expected in SPOTS[label].items():
        bill = next(b for b in bills if b.code == code)
        assert _as_tuple(bill.composition) == expected, f"{label} {code} 构成与源表-03 不一致"

    deltas = []
    gaps = []
    for bill in bills:
        csum = bill.composition.total()
        delta = (csum - bill.price).copy_abs()
        if delta > 0:
            deltas.append((bill.code, csum, bill.price, delta))
        assert delta <= MAX_COMPONENT_SUM_DELTA, (
            f"{label} {bill.code} 构成之和 {csum} 与单价 {bill.price} 相差 {delta}，超过分位上限 {MAX_COMPONENT_SUM_DELTA}"
        )
        line = (bill.qty * csum).quantize(FEN, rounding=ROUND_HALF_UP)
        if line != bill.amount:
            gaps.append(line - bill.amount)
        # 工程量 × 全费用综合单价（分位）应等于表-08 合价
        assert (bill.qty * bill.price).quantize(FEN, rounding=ROUND_HALF_UP) == bill.amount

    assert sum(gaps, Decimal("0")) == gap_sum, f"{label} 工程量×构成累计缺口应为 {gap_sum}，实际 {sum(gaps, Decimal('0'))}"
    # 缺口如实记录，不允许用构成去改合价
    if gap_sum != 0:
        assert gaps, f"{label} 应列出行级缺口"
