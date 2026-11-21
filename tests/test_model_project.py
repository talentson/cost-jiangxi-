# -*- coding: utf-8 -*-
"""工程模型四层：Project → Unit → Section → BillItem → QuotaItem。"""
from decimal import Decimal

from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
from tools.pricing_cli import project_from_dict, project_to_dict


def _quota(no: str, amount: str) -> QuotaItem:
    return QuotaItem(
        no=no, name="子目", unit="1000m2",
        qty=Decimal("0.001"), price=Decimal("570.48"), amount=Decimal(amount),
    )


def test_bill_item_keeps_its_amount_and_children():
    q = _quota("A1-130", "0.57")
    b = BillItem(
        code="010101001001", name="平整场地", feature="土壤类别:三类土",
        unit="m2", qty=Decimal("100"), price=Decimal("0.57"), amount=Decimal("57.00"),
    )
    b.quotas.append(q)
    assert b.amount == Decimal("57.00")
    assert len(b.quotas) == 1


def test_project_total_sums_all_bills_across_units():
    b1 = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                  qty=Decimal("100"), price=Decimal("0.57"), amount=Decimal("57.00"))
    b2 = BillItem(code="010103001001", name="回填方", feature="", unit="m3",
                  qty=Decimal("10"), price=Decimal("12.34"), amount=Decimal("123.40"))
    section = Section(name="土石方工程", bills=[b1, b2])
    unit_project = Unit(name="单位工程", sections=[section])
    project = Project(name="测试工程", units=[unit_project])
    assert project.total() == Decimal("180.40")


def test_project_keeps_system_binding():
    p = Project(name="demo", units=[], system_id="jx-2013-2017", contract_type="单价合同", status=None)
    assert p.system_id == "jx-2013-2017"
    assert p.contract_type == "单价合同"


def test_project_dict_roundtrip_keeps_system_id():
    project = Project(
        name="demo",
        units=[],
        system_id="jx-2013-2017",
        contract_type="单价合同",
        status=None,
    )
    data = project_to_dict(project)
    assert data["system_id"] == "jx-2013-2017"
    assert data["contract_type"] == "单价合同"
    restored, _caliber, _status = project_from_dict(data)
    assert restored.system_id == "jx-2013-2017"
    assert restored.contract_type == "单价合同"
