# -*- coding: utf-8 -*-
"""2008 清单 + 江西2004 定额与费用文件：人材机分解 + 费用恒等式。

口径变了（2026-11-17）：费率不再借 2017 费用定额，改由
`out/取费程序_江西2004.csv` 的江西2004费用文件（工料法）取；
总造价键从「K」改为该文件的「M」（该文件 K 是增值税进项税额、L 是销项税额）。
"""
from decimal import Decimal

from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
from tools.engine.pricing import price_project

# 真实 2004 定额：tj2005 / A1-1 人工平整场地（基价 238.53，含人/材/机）
QUOTA_NO = "A1-1"
QUOTA_LIB = "tj2005"
SYSTEM = "jx-2008-2004"


def _project_with_one_quota(qty: str) -> Project:
    bill = BillItem(
        code="010101001001", name="平整场地", feature="", unit="m2",
        qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"),
    )
    bill.quotas.append(QuotaItem(no=QUOTA_NO, name="人工平整场地", unit="100m2",
                                 qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0")))
    section = Section(name="土石方工程", bills=[bill])
    return Project(name="算例", units=[Unit(name="单位工程", sections=[section])])


def test_pricing_identity_closes():
    result = price_project(_project_with_one_quota("100"), system_id=SYSTEM,
                           profession="建筑工程")
    assert result.check() == Decimal("0.00"), f"恒等式未闭合：{result.check()}"


def test_pricing_has_all_fee_components():
    result = price_project(_project_with_one_quota("100"), system_id=SYSTEM,
                           profession="建筑工程")
    fee = result.fee
    for key in ("A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M"):
        assert key in fee, f"缺费用项 {key}"
    assert result.total_key == "M", "2008 体系的总造价键是 M，不是 K"
    assert fee["M"] > fee["A"] + fee["B"] + fee["C"], "总造价应大于直接工程费（含取费）"


def test_fee_rate_comes_from_2004_file_not_2017():
    """费率必须是江西2004费用文件，不能是 2017 费率表。"""
    result = price_project(_project_with_one_quota("100"), system_id=SYSTEM,
                           profession="建筑工程")
    assert result.program_id == "jx-2004-fee"
    assert result.rate_source.replace("\\", "/").endswith("取费程序_江西2004.csv")


def test_missing_quota_is_reported_not_silently_zero():
    p = _project_with_one_quota("100")
    p.units[0].sections[0].bills[0].quotas[0].no = "ZZ-999"
    result = price_project(p, system_id=SYSTEM, profession="建筑工程")
    assert result.missing, "查不到的定额必须记账，不能静默当 0"
    assert result.missing[0][1] == "ZZ-999"
