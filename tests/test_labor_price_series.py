# -*- coding: utf-8 -*-
"""人工价差按「定额库/专业系列」取倍数（2026-11-19，计价测试 实测驱动）。

背景：判据①「67/67 条人工倍数恒为 2.5532」**不成立**。
  A 建筑 tj2005  60/23.5 = 2.553191   57/59
  B 装饰 zs2005  73/33.5 = 2.179104    8/8
  ⇒ 8 条装饰行按 2.5532 算，每条都被放大 2.5532/2.1791 = 1.1717 倍。

真值（nas 本件）：正确分系列替换 55,170.33；统一 2.5532 得 55,871.29，多 700.96。

本文件先红后绿：`labor_price` 支持 {库: (定额单价, 市场单价)}。
"""
from decimal import Decimal

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

TJ = "tj2005"
ZS = "zs2005"
SERIES = {TJ: (Decimal("23.5"), Decimal("60")), ZS: (Decimal("33.5"), Decimal("73"))}


def _project(*quotas: str) -> Project:
    """一个清单挂多条定额——模拟「建筑清单里套了装饰册子目」的真实形态。"""
    bill = BillItem(code="010101001001", name="示例", feature="", unit="m2",
                    qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0"))
    for no in quotas:
        bill.quotas.append(QuotaItem(no=no, name="", unit="", qty=Decimal("1"),
                                     price=Decimal("0"), amount=Decimal("0")))
    return Project(name="人工分系列算例",
                   units=[Unit(name="单位工程", sections=[Section(name="土建", bills=[bill])])])


def _price(proj, **kw):
    return price_project(proj, system_id="jx-2008-2004", profession="建筑工程", **kw)


def test_per_series_factor_applies_each_lib_own_ratio():
    base = _price(_project("A6-29", "B1-1"))
    assert set(base.labor_by_lib) == {TJ, ZS}, base.labor_by_lib
    priced = _price(_project("A6-29", "B1-1"), labor_price=SERIES)
    expect = (base.labor_by_lib[TJ] * Decimal("60") / Decimal("23.5")
              + base.labor_by_lib[ZS] * Decimal("73") / Decimal("33.5"))
    assert abs(priced.labor - expect) <= Decimal("0.01"), (priced.labor, expect)


def test_uniform_ratio_overstates_decor_rows():
    """统一 2.5532 会把装饰行多算 17.17%——这正是 55,871.29 与 55,170.33 的差。

    差额应恰等于「装饰行定额人工费 × (60/23.5 − 73/33.5)」，不是随手放宽的界。
    """
    base = _price(_project("A6-29", "B1-1"))
    uniform = _price(_project("A6-29", "B1-1"),
                     labor_price=(Decimal("23.5"), Decimal("60")))
    series = _price(_project("A6-29", "B1-1"), labor_price=SERIES)
    expect = base.labor_by_lib[ZS] * (Decimal("60") / Decimal("23.5")
                                      - Decimal("73") / Decimal("33.5"))
    diff = uniform.labor - series.labor
    assert abs(diff - expect) <= Decimal("0.02"), (diff, expect)
    # 相对多算 = 2.5532/2.1791 − 1 = 17.17%
    assert abs(diff / series.labor - Decimal("0")) > Decimal("0")


def test_missing_series_is_not_silently_adjusted():
    """只给了建筑单价时，装饰行不得按建筑倍数硬套——留原值并披露。"""
    base = _price(_project("A6-29", "B1-1"))
    priced = _price(_project("A6-29", "B1-1"), labor_price={TJ: SERIES[TJ]})
    assert priced.labor_series_missing == [ZS], priced.labor_series_missing
    assert "未给人工单价" in priced.labor_note
    # 建筑行照常放大，装饰行留在定额价
    expect = (base.labor_by_lib[TJ] * Decimal("60") / Decimal("23.5")
              + base.labor_by_lib[ZS])
    assert abs(priced.labor - expect) <= Decimal("0.01"), (priced.labor, expect)


def test_per_series_reverse_restores_base():
    base = _price(_project("A6-29", "B1-1"))
    same = _price(_project("A6-29", "B1-1"),
                  labor_price={TJ: (Decimal("23.5"), Decimal("23.5")),
                               ZS: (Decimal("33.5"), Decimal("33.5"))})
    assert same.labor == base.labor


def test_plain_tuple_still_uniform():
    """旧签名（单个二元组）保持原行为：全件同一个倍数。"""
    base = _price(_project("A6-29", "B1-1"))
    priced = _price(_project("A6-29", "B1-1"),
                    labor_price=(Decimal("23.5"), Decimal("60")))
    assert priced.labor == (base.labor * Decimal("60") / Decimal("23.5")).quantize(Decimal("0.01"))
    assert priced.labor_series_missing == []
