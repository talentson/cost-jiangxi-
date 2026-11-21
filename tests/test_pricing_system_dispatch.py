# -*- coding: utf-8 -*-
"""Task 5：按体系选库组价的不变量（先红后绿）。

要守住的是「三套体系不得互相顶替」，而不是「算得对不对」：
  ① 未知 system_id → UnknownSystemError；工程已绑定别的体系 → MixedSystemError（不覆盖、不混算）
  ② 2008 分支的费用键必须是字母行空间，**不得混入中文键**（分部分项/措施/…/规费/总造价）
  ③ 2013 分支：官方统一基价未入账的编号 → 记 missing、status=缺定额价、total=0，
     **不得回退 tj2005 借价**（有官方价的路径见 tests/test_official_2017_price.py）
  ④ 2024 分支：fee 键只能是 分部分项/措施/其他/增值税/总造价，**不得出现「规费」**，status=待核实
"""
import os
from decimal import Decimal

import pytest

from tools.engine import pricing
from tools.engine.pricing import price_project
from tools.engine.system_registry import MixedSystemError, UnknownSystemError, get_system
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.exists(os.path.join(WS, "out", "sjms_quota.sqlite"))
GLD = os.path.exists(os.path.join(WS, "out", "gld.sqlite"))

CN_KEYS = ("分部分项", "措施", "其他", "规费", "税金", "增值税", "总造价")


def _project(no: str = "A1-1", qty: str = "100") -> Project:
    bill = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=no, name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="体系分派算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土石方", bills=[bill])])])


def test_unknown_system_raises():
    with pytest.raises(UnknownSystemError):
        price_project(_project(), system_id="jx-1999-xxx", profession="建筑工程")


def test_bound_system_mismatch_raises_without_overwrite():
    project = _project()
    project.system_id = "jx-2013-2017"
    with pytest.raises(MixedSystemError):
        price_project(project, system_id="jx-2008-2004", profession="建筑工程")
    assert project.system_id == "jx-2013-2017", "不得覆盖工程已绑定的体系"


def test_fee_keys_must_stay_in_own_system_space():
    """键空间混用必须判出来：2008 不得带中文键，中文体系不得带字母键或超集键。"""
    assert pricing.check_fee_keys("jx-2008-2004", {"A": Decimal("1"), "K": Decimal("1")}) == []
    bad_2008 = pricing.check_fee_keys("jx-2008-2004",
                                      {"A": Decimal("1"), "分部分项": Decimal("2")})
    assert bad_2008, "2008 体系出现中文键 = 混用"
    bad_2024 = pricing.check_fee_keys(
        "jx-2024-pending",
        {"分部分项": Decimal("1"), "措施": Decimal("1"), "其他": Decimal("1"),
         "增值税": Decimal("1"), "总造价": Decimal("2"), "规费": Decimal("3")})
    assert bad_2024, "2024 体系出现「规费」= 用了旧口径"
    bad_2013 = pricing.check_fee_keys("jx-2013-2017",
                                      {"分部分项": Decimal("1"), "A": Decimal("1")})
    assert bad_2013, "2013 体系出现字母键 = 混用"


@pytest.mark.skipif(not DB, reason="缺 out/sjms_quota.sqlite")
def test_2008_uses_2004_quota_and_no_chinese_keys():
    result = price_project(_project(), system_id="jx-2008-2004", profession="建筑工程")
    assert not [k for k in result.fee if k in CN_KEYS], "2008 分支不得出现中文费用键"
    assert result.fee["A"] > Decimal("0"), result.fee
    assert result.check() == Decimal("0.00"), result.check()


@pytest.mark.skipif(not GLD, reason="缺 out/gld.sqlite")
def test_2013_blocked_by_missing_base_price_not_borrowed():
    result = price_project(_project(no="A1-1"), system_id="jx-2013-2017",
                           profession="建筑工程")
    assert result.missing, "官方统一基价未入账必须记 missing，不能静默当 0"
    assert result.status == "缺定额价", result.status
    assert result.total() == Decimal("0.00"), "取不到价时不得出总造价"
    assert set(result.fee) <= set(get_system("jx-2013-2017").fee_keys), result.fee


def test_2024_pending_has_no_规费_and_is_marked():
    result = price_project(_project(), system_id="jx-2024-pending", profession="建筑工程")
    assert "规费" not in result.fee, "2024 口径没有「规费」这一项"
    assert set(result.fee) <= set(get_system("jx-2024-pending").fee_keys), result.fee
    assert result.status == "待核实", result.status
    assert result.missing, "2024 无定额序列，必须记 missing"
