# -*- coding: utf-8 -*-
"""PriceResult 的两个披露标志位（Chief 2026-11-20 ③）。

为什么要有这两句而不是让人「自己知道」：
  ① `bill_rules_used=False` —— `pricing.py` 全文不消费 bill_rules，取价只按体系
     选定额库与费用文件。于是 8,634.87 这类数是「过了定额与取费」的数，
     **不是**「过了 2013 清单校验（编码合规/项目特征/计量单位）」的数。
     缺这句，读者会把二者当同一件事。
  ② `labor_source` —— 人工 64/78 是**按件从工程参数读来的**，不是体系固有值。
     缺这句，下一个人会以为「选了 jx-2013-2004 就自动是 64/78」。

设计同 `price_diff_note()`：方法**永不为空**，出件层「引擎有就照抄」，
空串会把整行披露吞掉，比没有更糟。
"""
from decimal import Decimal

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project() -> Project:
    bill = BillItem(code="010606001001", name="钢梯", feature="", unit="t",
                    qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no="A6-29", name="钢梯子制作 踏步式", unit="t",
                                 qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0")))
    return Project(name="标志位算例",
                   units=[Unit(name="u", sections=[Section(name="s", bills=[bill])])])


def _price(**kw):
    return price_project(_project(), system_id="jx-2013-2004",
                         profession="金属结构制作安装工程", **kw)


def test_bill_rules_not_used_even_when_total_is_real():
    """出数件也必须写「清单规则未参与」——出数不等于过了清单校验。"""
    r = _price()
    assert r.total_usable() is True, r.missing
    assert r.bill_rules_used is False
    note = r.bill_rules_note()
    assert "未参与本次取价" in note
    assert "清单" in note and "校验" in note


def test_labor_source_absent_writes_base_price_not_empty():
    """没传人工单价时不能留空串：留空读者会以为「没这句」而不是「用的是基期价」。"""
    r = _price()
    assert r.labor_source == ""
    note = r.labor_source_note()
    assert note.strip(), "披露句永不为空"
    assert "定额基期价" in note


def test_labor_source_records_who_passed_the_price():
    r = _price(labor_price={"tj2005": (Decimal("23.5"), Decimal("64"))},
               labor_price_source="按件：InfoPriceDesc.xml")
    note = r.labor_source_note()
    assert "按件：InfoPriceDesc.xml" in note, note
    assert "23.5" in note and "64" in note and "2.723404" in note, note
    assert r.labor_base == Decimal("744.48"), r.labor_base        # 单条夹具的层1 人工
    assert r.labor == Decimal("2027.52"), r.labor


def test_labor_source_unclaimed_origin_is_said_out_loud():
    """调用方没说是工程参数还是预设常量 → 明说「来源未标注」，不假装知道。"""
    r = _price(labor_price={"tj2005": (Decimal("23.5"), Decimal("64"))})
    assert "来源未标注" in r.labor_source_note()


def test_uniform_two_tuple_also_carries_source():
    r = _price(labor_price=(Decimal("23.5"), Decimal("60")), labor_price_source="预设常量")
    note = r.labor_source_note()
    assert "预设常量" in note and "23.5" in note and "60" in note, note


def test_flags_do_not_change_the_money():
    """标志位是披露，不许动金额：加与不加，total 必须逐分相同。"""
    assert _price().total() == _price().total() == Decimal("6938.11")
