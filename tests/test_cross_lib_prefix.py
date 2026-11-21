# -*- coding: utf-8 -*-
"""跨库命中要分「分册归属」与「真借价」（外援 2026-11-19 提，引擎补边界）。

现状问题：`cross_lib_hits` 把「命中库 ≠ 映射库」一律当异常，于是
建筑工程套 B5-259（红丹防锈漆，B 系定额只存在于 zs2005）也被报成「借价」，
`trust_level` 被压成「受限」——**把正常分册分工报成缺陷**。

判据（按编号前缀的归属库）：
  ① 命中库 == 该编号前缀的归属库   ⇒ 分册命中（series_hits），**不进受限**
  ② 命中库 ≠ 归属库                ⇒ 真借价（cross_lib_hits），进受限

边界（本条实现不覆盖，留待单独判据）：市政专业套 A1-1 这类「专业有自己的册、
却用了别册」的情况，按前缀会落进 ①；要抓它必须再加「本专业册内有无同类定额」，
不能用前缀一条规则包打。
"""
from decimal import Decimal

from tools.engine import pricing
from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project(quota_no: str, qty: str = "1") -> Project:
    bill = BillItem(code="010604002001", name="钢吊车梁", feature="", unit="t",
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="跨库分类算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="钢结构", bills=[bill])])])


def test_same_library_is_not_cross_lib():
    res = price_project(_project("A6-29"), system_id="jx-2008-2004", profession="建筑工程")
    assert res.cross_lib_hits == []
    assert res.series_hits == []


def test_decoration_quota_in_building_bill_is_series_hit():
    """B5-259 只存在于装饰库 → 建筑清单套它属分册分工，不算借价。"""
    res = price_project(_project("B5-259"), system_id="jx-2008-2004", profession="建筑工程")
    assert res.cross_lib_hits == [], res.cross_lib_hits
    assert len(res.series_hits) == 1, res.series_hits
    _bill, no, mapped, hit = res.series_hits[0]
    assert no == "B5-259"
    assert mapped == "tj2005" and hit == "zs2005"


def test_series_hit_does_not_degrade_trust_level():
    """分册命中不得把金额可信度压成「受限」。"""
    res = price_project(_project("B5-259"), system_id="jx-2008-2004", profession="建筑工程")
    assert res.trust_level() != "受限", res.trust_level()


def test_prefix_owner_is_data_driven():
    """归属库从库内数据推导，不写死常量。"""
    import sqlite3

    con = sqlite3.connect("file:out/sjms_quota.sqlite?mode=ro", uri=True)
    assert pricing.prefix_owner_lib(con, "B5-259") == "zs2005"
    assert pricing.prefix_owner_lib(con, "A6-29") == "tj2005"
