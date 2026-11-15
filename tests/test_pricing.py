# -*- coding: utf-8 -*-
"""2004 基价法计价：人材机分解 + 费用恒等式。"""
from decimal import Decimal

from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
from tools.engine.pricing import price_project

# 真实 2004 定额：tj2005 / A1-1 人工平整场地（基价 238.53，含人/材/机）
QUOTA_NO = "A1-1"
QUOTA_LIB = "tj2005"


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
    result = price_project(_project_with_one_quota("100"), profession="建筑工程")
    assert result.check() == Decimal("0.00"), f"恒等式未闭合：{result.check()}"


def test_pricing_has_all_fee_components():
    result = price_project(_project_with_one_quota("100"), profession="建筑工程")
    fee = result.fee
    for key in ("A", "B", "C", "E", "F", "G", "H", "J", "K"):
        assert key in fee, f"缺费用项 {key}"
    assert fee["K"] > fee["A"] + fee["B"] + fee["C"], "总造价应大于人材机合计（含取费）"


def test_missing_quota_is_reported_not_silently_zero():
    p = _project_with_one_quota("100")
    p.units[0].sections[0].bills[0].quotas[0].no = "ZZ-999"
    result = price_project(p, profession="建筑工程")
    assert result.missing, "查不到的定额必须记账，不能静默当 0"
