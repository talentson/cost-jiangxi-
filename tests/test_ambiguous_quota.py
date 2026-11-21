# -*- coding: utf-8 -*-
"""同库重号（同编号多行、基价不同）必须判歧义，不许 LIMIT 1 静默取一条。

实测（2026-11-19）：`sjms_quota.quota` 里
  跨库重号 0 个（同一编号只出现在 1 个库）——数据侧那条成立；
  同库重号 **42 个，全部在 sz2006，且每组的基价都不同**（如 2-74：887.33 / 1157.75）。

原实现 `WHERE 库=? AND 编号=? LIMIT 1` 取到哪一条由行序决定——**静默的任意值**，
金额照出、不报错。Chief 2026-11-19 定：「裸编码取价 → 歧义，不出数」。

判据：
  ① 重号且价不同 → 该子目记 missing（原因含「歧义」），**不进金额**；
  ② 重号且价相同 → 照常取（不制造噪声）；
  ③ 单行 → 照常取。
"""
from decimal import Decimal

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

DUP_NO = "2-74"        # sz2006 内两行：887.33 / 1157.75
DUP_SAME = None        # 价相同的重号在库里没有，用单行编号代替
ONE_NO = "A6-29"       # tj2005 单行：5246.48


def _project(quota_no: str, qty: str = "1") -> Project:
    bill = BillItem(code="040202001001", name="路床整形", feature="", unit="m2",
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="同库重号算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="道路", bills=[bill])])])


def test_same_lib_duplicate_with_different_price_is_ambiguous():
    res = price_project(_project(DUP_NO), system_id="jx-2008-2004",
                        profession="市政建筑工程")
    assert res.missing, "重号歧义必须记缺项"
    code, no, why = res.missing[0]
    assert no == DUP_NO
    assert "歧义" in why, why
    assert res.labor == Decimal("0.00") and res.material == Decimal("0.00"), \
        "歧义不得进金额"
    assert res.ambiguous_quota and res.ambiguous_quota[0][1] == DUP_NO


def test_single_row_quota_prices_normally():
    res = price_project(_project(ONE_NO), system_id="jx-2008-2004", profession="建筑工程")
    assert res.missing == [], res.missing
    assert res.ambiguous_quota == []
    assert res.labor > 0


def test_ambiguous_list_records_all_candidate_prices():
    res = price_project(_project(DUP_NO), system_id="jx-2008-2004",
                        profession="市政建筑工程")
    _bill, _no, _lib, prices = res.ambiguous_quota[0]
    assert len(prices) >= 2, prices
    assert len(set(prices)) >= 2, "候选价必须不止一个，否则不是歧义"
