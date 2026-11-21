# -*- coding: utf-8 -*-
from __future__ import annotations

from decimal import Decimal

import pytest

import tools.engine.bill_rules as bill_rules
from tools.engine.bill_rules import (
    feature_mismatch,
    missing_bill_fields,
    non_competitive_fee_names,
    qty_deviation_ratio,
    should_adjust_unit_price,
)
from tools.engine.system_registry import UnknownSystemError
from tools.model.project import BillItem


def _bill(**kwargs) -> BillItem:
    data = dict(
        code="010101001001",
        name="平整场地",
        feature="土壤类别:一二类土",
        unit="m2",
        qty=Decimal("100"),
        price=Decimal("0"),
        amount=Decimal("0"),
    )
    data.update(kwargs)
    return BillItem(**data)


def test_missing_feature_is_reported():
    assert "feature" in missing_bill_fields(_bill(feature=""))


def test_complete_bill_has_no_missing_fields():
    assert missing_bill_fields(_bill()) == []


def test_2013_adjusts_when_deviation_exceeds_15_percent():
    assert should_adjust_unit_price("jx-2013-2017", Decimal("100"), Decimal("116")) is True


def test_2013_does_not_adjust_at_exactly_15_percent():
    assert should_adjust_unit_price("jx-2013-2017", Decimal("100"), Decimal("115")) is False


def test_2024_also_uses_15_percent_threshold():
    assert should_adjust_unit_price("jx-2024-pending", Decimal("100"), Decimal("84")) is True
    assert should_adjust_unit_price("jx-2024-pending", Decimal("100"), Decimal("85")) is False


def test_2008_does_not_borrow_15_percent_without_contract_range():
    assert should_adjust_unit_price("jx-2008-2004", Decimal("100"), Decimal("116")) is False


def test_qty_deviation_ratio_is_signed_decimal():
    assert qty_deviation_ratio(Decimal("100"), Decimal("116")) == Decimal("0.16")
    assert qty_deviation_ratio(Decimal("100"), Decimal("84")) == Decimal("-0.16")


def test_qty_deviation_ratio_rejects_zero_bill_qty():
    with pytest.raises(ValueError):
        qty_deviation_ratio(Decimal("0"), Decimal("10"))


def test_2024_non_competitive_fees_exclude_guifei():
    names = non_competitive_fee_names("jx-2024-pending")
    assert "规费" not in names
    assert "安全生产措施费" in names


def test_2008_and_2013_non_competitive_fees_include_safety_premium_and_tax():
    for system_id in ("jx-2008-2004", "jx-2013-2017"):
        names = non_competitive_fee_names(system_id)
        assert "安全文明施工费" in names
        assert "规费" in names
        assert "税金" in names


def test_feature_mismatch_is_true_when_one_character_differs():
    bill = _bill(feature="土壤类别:一二类土")
    assert feature_mismatch(bill, "土壤类别:一二类土加") is True
    assert feature_mismatch(bill, "土壤类别:一二类土") is False


def test_feature_mismatch_ignores_whitespace():
    bill = _bill(feature="  土壤类别:一二类土  ")
    assert feature_mismatch(bill, "土壤类别: 一二类土") is False


def test_unknown_system_is_rejected_not_defaulted():
    """未登记体系必须抛错。若静默按「不调价/无不可竞争费」返回，
    调用方看到的是 False/空元组，与「这条规则本批不适用」完全一样。"""
    with pytest.raises(UnknownSystemError):
        non_competitive_fee_names("jx-9999")
    with pytest.raises(UnknownSystemError):
        should_adjust_unit_price("jx-9999", Decimal("100"), Decimal("116"))


def test_2024_fee_names_use_vat_wording_not_tax_word():
    """2024 用「增值税」；「税金」是 2008/2013 的用字，不得混进 2024。"""
    names = non_competitive_fee_names("jx-2024-pending")
    assert "增值税" in names
    assert "税金" not in names


def test_threshold_is_decimal_not_float():
    """阈值必须是 Decimal("0.15")：float 0.15 参与比较会在边界（100→115）上抖。"""
    assert bill_rules._DEVIATION_THRESHOLD == Decimal("0.15")
    assert not isinstance(bill_rules._DEVIATION_THRESHOLD, float)
