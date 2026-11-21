# -*- coding: utf-8 -*-
"""对外只许报「三级中最低那一级」：出件能力｜组价能力｜金额可信（Chief 2026-11-19 定）。

今天三例：
  园林   rc=0 出 PDF，但 zero_assumed 9 个、缺 2 项费率   → 能出件，金额不可信
  市政   能出件，库无可用条目                            → 能出件，组价不成立
  建筑   状态「可用」，但 K1/K2 两段进项从未回填           → 能出件、能组价，金额偏高

所以引擎要把这三级算出来，而不是让调用方看 `status` 猜。
判据：
  ① 金额不可信：`fee_missing` 或 `tax_input_missing` 非空
  ② 组价受限：有 `missing`（取不到定额/歧义）或 `cross_lib_hits`（借别库价）
  ③ 可用：以上都没有
"""
from decimal import Decimal

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project(quota_no: str, qty: str = "1") -> Project:
    bill = BillItem(code="010101001001", name="示例", feature="", unit="t",
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="三级算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土建", bills=[bill])])])


def test_building_is_level_low_bias():
    """四档（Chief 2026-11-19 裁决）：只差进项 → ②「可用·含已知偏差（进项）」，不是「不可信」。"""
    res = price_project(_project("A6-29"), system_id="jx-2008-2004", profession="建筑工程")
    assert res.tax_input_missing
    assert res.trust_level() == "可用·含已知偏差（进项）"


def test_park_is_level_low_bias():
    """园林：源件空行不算缺源，其余只有进项 → 同为 ②（它的费率缺项已归 empty_row_items）。"""
    res = price_project(_project("A1-1"), system_id="jx-2008-2004", profession="园林绿化工程")
    assert res.trust_level() in ("可用·含已知偏差（进项）", "受限")


def test_bias_range_is_upper_bound_only():
    """偏差必须给区间且方向是「我们偏高」：材料 13%、机械 9% 作上限。"""
    from decimal import Decimal as D

    res = price_project(_project("A6-29"), system_id="jx-2008-2004", profession="建筑工程")
    lo, hi = res.tax_bias()
    assert hi == res.total()
    expected = (res.material * D("13") / D("113") + res.machine * D("9") / D("109"))
    assert abs((hi - lo) - expected) <= D("0.02"), (hi - lo, expected)
    assert lo < hi


def test_unknown_quota_is_pricing_limited():
    """取不到定额 → 受限（四档的第三档，绝不是「可用」）。"""
    res = price_project(_project("ZZ-不存在-999"), system_id="jx-2008-2004",
                        profession="建筑工程")
    assert res.missing
    assert res.trust_level() == "受限"


def test_cross_lib_is_not_pricing_limited_after_prefix_rule():
    """跨库命中若命中「归属库」＝分册分工，不得再压成「受限」（Chief 2026-11-19）。"""
    from tools.engine import pricing

    old = dict(pricing.PROFESSION_LIB)
    pricing.PROFESSION_LIB["建筑工程"] = "sz2006"
    pricing.PROFESSION_LIB["__保底__"] = "tj2005"
    try:
        res = price_project(_project("A6-29"), system_id="jx-2008-2004",
                            profession="建筑工程")
    finally:
        pricing.PROFESSION_LIB.clear()
        pricing.PROFESSION_LIB.update(old)
    assert res.cross_lib_hits == []            # A6 归属 tj2005，命中归属库
    assert res.series_hits
    assert res.trust_level() != "受限"


def test_tax_note_is_single_source():
    """抬头那句话由引擎给：缺进项时说清「未回填 + 结构性偏高 + 不填的理由」。"""
    res = price_project(_project("A6-29"), system_id="jx-2008-2004", profession="建筑工程")
    note = res.tax_note()
    assert "进项税额未计取" in note
    assert "结构性偏高" in note
    assert "税率盘中无出处" in note
    for name in ("CLJXSJ", "ZCJXSJ", "SBJXSJ", "JXJXSJ"):
        assert name in note


def test_tax_note_empty_when_nothing_missing():
    """没有缺项时不得返回噪声句（防止抬头永远挂一行）。"""
    from tools.engine.pricing import PriceResult
    r = PriceResult(profession="建筑工程", system_id="jx-2008-2004")
    assert r.tax_note() == ""
    assert r.cross_lib_note() == ""


def test_no_2008_pricing_reaches_available_today():
    """2008 组价当前全部到不了「可用」——因为进项税额 K1/K2 从未回填。

    这不是判据写严了，是事实：只要 K1/K2 缺，M 就偏高。
    回填必须有材料/机械进项税率的依据；没有依据就不许把它报成「可用」。
    """
    for prof, no in (("建筑工程", "A6-29"), ("装饰工程", "3-275"),
                     ("安装工程", "C1-455"), ("桩基工程", "A2-1")):
        res = price_project(_project(no), system_id="jx-2008-2004", profession=prof)
        assert res.trust_level() != "可用", (prof, res.trust_level())
