# -*- coding: utf-8 -*-
"""2017 定额（std17_item_v2 A 级）基价法试算：恒等式必须闭合。"""
from decimal import Decimal

from tools.engine.pricing import price_std17_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project(codes):
    bills = []
    for code in codes:
        bill = BillItem(code="010101001001", name="测试清单", feature="", unit="100m²",
                        qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0"))
        bill.quotas.append(QuotaItem(no=code, name="", unit="100m²",
                                     qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0")))
        bills.append(bill)
    return Project(name="2017算例", units=[Unit(name="单位工程", sections=[Section(name="章", bills=bills)])])


def test_std17_identity_closes_and_reports_missing():
    res = price_std17_project(_project(["1-137", "2-82"]))
    assert res.fee["总造价"] > 0, "总造价不应为 0"
    assert res.check() == Decimal("0.00"), f"恒等式未闭合：{res.check()}"
    assert res.missing == [], f"不该有缺失：{res.missing}"
    assert res.status == "待核实", f"OCR 试算不得标成可用：{res.status}"


def test_std17_unknown_code_is_recorded():
    res = price_std17_project(_project(["Z-不存在"]))
    assert res.missing, "查不到的 2017 定额必须记账"
    assert res.status == "待核实", f"缺项时也不得标成可用：{res.status}"
