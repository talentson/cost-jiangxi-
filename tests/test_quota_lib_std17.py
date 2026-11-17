# -*- coding: utf-8 -*-
"""2017 定额码经 quota_lib 取价（组价链路 fallback 到 std17_item_v2）。"""
from decimal import Decimal

import pytest

from tools.engine import quota_lib


def test_std17_code_resolves_with_labor_and_base():
    cons, checks = quota_lib.consumption("1-135")
    assert cons is not None, "2017 定额码必须能在引擎里取到价"
    assert checks["来源"] == "std17_item_v2", checks
    labor = [c for c in cons if c["kind"] == "人工"]
    assert labor and labor[0]["price"] > 0, cons


def test_unknown_code_still_returns_none():
    cons, checks = quota_lib.consumption("ZZ-999")
    assert cons is None and checks is None
