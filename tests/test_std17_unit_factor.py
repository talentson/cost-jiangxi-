# -*- coding: utf-8 -*-
"""2017 基价法必须按定额单位系数归一：100m² 的 515.58 元 → 每 m² 5.16 元。"""
from decimal import Decimal

from tools.engine.pricing import price_std17_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _one(code: str, qty: str) -> Project:
    b = BillItem(code="041001001001", name="拆除路面", feature="", unit="m2",
                 qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    b.quotas.append(QuotaItem(no=code, name="", unit="m2", qty=Decimal(qty),
                              price=Decimal("0"), amount=Decimal("0")))
    return Project(name="单位系数", units=[Unit(name="u", sections=[Section(name="s", bills=[b])])])


def test_unit_factor_is_applied():
    res = price_std17_project(_one("1-135", "1"), "建筑工程")
    # 1-135 基价 515.58 / 单位系数 100 = 5.1558 → 1 单位清单的分部分项应约 5.16，而不是 515.58
    assert res.fee["分部分项"] == Decimal("5.16").quantize(Decimal("0.01")) or \
        abs(res.fee["分部分项"] - Decimal("5.16")) <= Decimal("0.01"), res.fee
    assert res.status == "待核实", f"OCR 试算不得标成可用：{res.status}"
