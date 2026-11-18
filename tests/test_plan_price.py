# -*- coding: utf-8 -*-
"""组价方案：同码历史套法成方案，按定额基价算每清单单位直接费，多方案并列不合并。"""
from decimal import Decimal

from tools.engine.plan_price import plans_for, summarize


def test_plans_for_known_code_have_rows_and_costs():
    plans = plans_for("010101003001")
    assert plans, "应有历史套法"
    for p in plans:
        assert p.rows
        for r in p.rows:
            assert r.base > 0
            assert r.cost == (r.base * r.content).quantize(Decimal("0.01"))
    s = summarize(plans)
    assert s["plans"] == len(plans)
    assert s["min"] <= s["median"] <= s["max"]


def test_unknown_code_returns_empty():
    assert plans_for("999999999") == []
