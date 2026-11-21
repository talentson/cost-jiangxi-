# -*- coding: utf-8 -*-
"""人工价差接进 M（总造价）：A1/A 用市场价人工，材料/机械仍定额价（2026-11-19 Chief 派）。

判据（Chief 12:28 那条）：
  ① 判据① 已改按族两条汇率 → 见 LABOR_PRICE_SERIES
  ② 替换后人工对齐 c5 口径：逐行可比，除 A7-9 外 66 行分文不差；总额差 8,815.65 全在 A7-9
  ③ 系数=1 的算例人工也必须变（已有）
  ④ 反向：倍数 1.0 → 人工退回层1

本文件补的是「进 M」这一段：
  ⑤ A1/A 用的是市场价人工 —— 光改 PriceResult.labor 不进费用程序，M 不会动
  ⑥ labor_base 保留层1 定额价人工，差额进 labor_diff，不许覆盖掉
  ⑦ 材料/机械不随人工动
  ⑧ 反向系数 1.0 时 M 必须回到未接价差的原值
"""
from decimal import Decimal

from tools.engine.pricing import LABOR_PRICE_SERIES, price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project(*quotas: str) -> Project:
    bill = BillItem(code="010101001001", name="示例", feature="", unit="m2",
                    qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0"))
    for no in quotas:
        bill.quotas.append(QuotaItem(no=no, name="", unit="", qty=Decimal("1"),
                                     price=Decimal("0"), amount=Decimal("0")))
    return Project(name="人工进M算例",
                   units=[Unit(name="单位工程", sections=[Section(name="土建", bills=[bill])])])


def _price(proj, **kw):
    return price_project(proj, system_id="jx-2008-2004", profession="建筑工程", **kw)


def test_market_labor_reaches_total():
    base = _price(_project("A6-29", "B1-1"))
    priced = _price(_project("A6-29", "B1-1"), labor_price=LABOR_PRICE_SERIES)
    assert priced.total() > base.total(), (base.total(), priced.total())
    assert priced.labor_diff > Decimal("0")


def test_labor_base_is_kept_not_overwritten():
    base = _price(_project("A6-29", "B1-1"))
    priced = _price(_project("A6-29", "B1-1"), labor_price=LABOR_PRICE_SERIES)
    assert priced.labor_base == base.labor
    assert priced.labor - priced.labor_base == priced.labor_diff


def test_material_and_machine_untouched():
    base = _price(_project("A6-29", "B1-1"))
    priced = _price(_project("A6-29", "B1-1"), labor_price=LABOR_PRICE_SERIES)
    assert priced.material == base.material
    assert priced.machine == base.machine


def test_A1_uses_market_labor():
    """费用程序的 A1（人工费基数）必须吃到市场价，否则 M 只是表面改了个字段。"""
    priced = _price(_project("A6-29", "B1-1"), labor_price=LABOR_PRICE_SERIES)
    assert priced.fee["A1"] == priced.labor


def test_reverse_factor_one_restores_total():
    base = _price(_project("A6-29", "B1-1"))
    same = _price(_project("A6-29", "B1-1"),
                  labor_price={"tj2005": (Decimal("23.5"), Decimal("23.5")),
                               "zs2005": (Decimal("33.5"), Decimal("33.5"))})
    assert same.labor == base.labor
    assert same.total() == base.total()


def test_uniform_mode_also_reaches_total():
    base = _price(_project("A6-29"))
    uni = _price(_project("A6-29"), labor_price=(Decimal("23.5"), Decimal("60")))
    assert uni.total() > base.total()
    assert uni.fee["A1"] == uni.labor


def test_component_identity_holds_in_both_modes():
    """A == 人工+材料+机械。今天我把统一方案的 A 报成 182,425.00，本该被这条拦住。"""
    for kw in ({}, {"labor_price": LABOR_PRICE_SERIES},
               {"labor_price": (Decimal("23.5"), Decimal("60"))}):
        r = _price(_project("A6-29", "B1-1"), **kw)
        a, three, diff = r.component_identity()
        assert abs(diff) <= Decimal("0.01"), (kw, a, three, diff)
