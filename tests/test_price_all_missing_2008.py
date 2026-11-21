# -*- coding: utf-8 -*-
"""阶段 4 闸门：总造价能不能当造价用 —— 判事实，不判 status 字符串。

来由（2026-11-20 契约现取）：编号全错的 2008 工程会得到
`status=可用 / total=0.00 / total_complete()=True`（因为 missing 按既有契约不参与
total_complete：缺定额 ≠ 组成项不齐）。页面若只看这两个就会写「可用 · 0.00」。

所以加一个**事实字段** `priced_quotas`（真正取到价的条数）与闸门 `total_usable()`：
  total_usable() = total_complete() and priced_quotas > 0
既有契约（total_complete 的含义）不动，页面与出件层改用 total_usable()。
"""
from decimal import Decimal

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project(*codes: str) -> Project:
    bill = BillItem(code="010101001001", name="算例", feature="", unit="m3",
                    qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0"))
    for c in codes:
        bill.quotas.append(QuotaItem(no=c, name="", unit="", qty=Decimal("1"),
                                     price=Decimal("0"), amount=Decimal("0")))
    return Project(name="全缺算例",
                   units=[Unit(name="u", sections=[Section(name="s", bills=[bill])])])


def test_all_missing_2008_total_is_not_usable():
    r = price_project(_project("ZZ-9"), system_id="jx-2008-2004", profession="建筑工程")
    assert r.quota_count == 1 and r.priced_quotas == 0
    assert r.total_complete() is True, "缺定额不改变「组成项齐不齐」，这是既有契约"
    assert r.total_usable() is False, "但一条价都没取到时，0.00 不是造价"
    assert any(m[1] == "ZZ-9" for m in r.missing)


def test_partial_missing_2008_total_still_usable():
    """有一条取到价就照常可用——闸门不许误伤正常工程。"""
    r = price_project(_project("A6-29", "ZZ-9"), system_id="jx-2008-2004",
                      profession="建筑工程")
    assert r.priced_quotas == 1 and r.quota_count == 2
    assert r.total_usable() is True


def test_no_quota_at_all_2008():
    r = price_project(_project(), system_id="jx-2008-2004", profession="建筑工程")
    assert r.quota_count == 0 and r.priced_quotas == 0
    assert r.total_usable() is False


def test_2013_all_missing_not_usable_and_status_is_missing_price():
    r = price_project(_project("ZZ-9"), system_id="jx-2013-2017", profession="建筑工程")
    assert r.status == "缺定额价"
    assert r.priced_quotas == 0
    assert r.total_usable() is False


def test_2013_priced_is_pending_verification():
    r = price_project(_project("2-54"), system_id="jx-2013-2017", profession="建筑工程")
    assert r.status == "待核实"
    assert r.priced_quotas == 1
    assert r.total_usable() is True


def test_2024_never_usable():
    r = price_project(_project("1-1"), system_id="jx-2024-pending", profession="建筑工程")
    assert r.priced_quotas == 0
    assert r.total_usable() is False
