# -*- coding: utf-8 -*-
"""进项税额的量级守卫：等于材料费本身即判红（Chief 2026-11-19 定）。

为什么需要它：`K1 = CLJXSJ+ZCJXSJ+SBJXSJ` 的 ratio 是空，值等于 base 原样；
如果有人把「材料费」当进项税额填进去，`K1 ≈ 材料费`——量纲错，总造价掉 65%，
而 `check` 仍然 0.00（K 自己参与恒等式）。所以必须有独立于恒等式的量级判据：

    进项税额必须 ≈ 含税额 × r/(1+r)，r 是税率（0 < r < 1）
    ⇒ 任何一项进项税额 ≥ 其对应金额的 50% 都是量纲错，判红

实测基准（同一工程）：材料 57,296.84、直接塞材料费时 K1 = 59,319.20（≈103%）；正确形态应是 ~6,600（13%/(1+13%)≈11.5%）。
"""
from decimal import Decimal

from tools.engine.pricing import price_project, tax_input_magnitude_violations
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project(quota_no: str, qty: str = "1") -> Project:
    bill = BillItem(code="010101001001", name="示例", feature="", unit="t",
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="进项量级算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土建", bills=[bill])])])


def test_current_state_has_no_violation():
    """现状四项为 0（缺源），不是量纲错——守卫不得把「没填」判成「填错」。"""
    res = price_project(_project("A6-29"), system_id="jx-2008-2004", profession="建筑工程")
    assert tax_input_magnitude_violations(res) == []


def test_raw_material_amount_would_be_flagged():
    """把材料费原值塞进进项税额 → 必须判红（这是那条 −65% 的错误形态）。"""
    res = price_project(_project("A6-29"), system_id="jx-2008-2004", profession="建筑工程")
    # 模拟「直接填材料费」：把税额写成材料费本身
    res.fee["K1"] = res.material
    bad = tax_input_magnitude_violations(res)
    assert bad, "材料费当进项税额必须被判红"
    assert bad[0][0] == "K1"


def test_plausible_tax_rate_passes():
    """按 13% 分离出来的税额（≈11.5%）应当通过。"""
    res = price_project(_project("A6-29"), system_id="jx-2008-2004", profession="建筑工程")
    res.fee["K1"] = (res.material / Decimal("1.13") * Decimal("0.13"))
    assert tax_input_magnitude_violations(res) == []
