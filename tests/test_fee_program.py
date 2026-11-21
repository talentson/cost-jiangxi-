# -*- coding: utf-8 -*-
"""按体系组价：三套费用程序分开、不互相顶替；总键与费项按体系各自成立。

对应计划 `docs/superpowers/plans/2026-11-17-pricing-systems-closure.md` Task 5。
"""
from decimal import Decimal

import pytest

from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
from tools.engine import fee_program
from tools.engine.pricing import price_project
from tools.engine.system_registry import MixedSystemError, get_system

SYSTEM_2008 = "jx-2008-2004"
SYSTEM_2013 = "jx-2013-2017"
SYSTEM_2024 = "jx-2024-pending"


def _one_bill_project(system_id: str, quota_no: str = "A1-1") -> Project:
    q = QuotaItem(no=quota_no, name="示例", unit="m2", qty=Decimal("1"),
                  price=Decimal("0"), amount=Decimal("0"))
    b = BillItem(code="010101001001", name="平整场地", feature="土壤类别: 一、二类土",
                 unit="m2", qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"))
    b.quotas.append(q)
    return Project(name="t", units=[Unit(name="u", sections=[Section(name="s", bills=[b])])],
                   system_id=system_id)


# ── ① 2008：总键是 M，费率来自江西2004费用文件 ─────────────────────
def test_2008_total_key_is_M_not_K():
    """江西2004费用文件里 K 是增值税进项税额、L 是销项税额、M 才是总造价。"""
    res = price_project(_one_bill_project(SYSTEM_2008), system_id=SYSTEM_2008,
                        profession="建筑工程")
    assert res.total_key == "M"
    assert get_system(SYSTEM_2008).total_key == "M"
    assert res.fee["M"] != res.fee["K"], "M 与 K 不能是同一个数（K 是进项税额）"
    assert res.check() == Decimal("0.00")


def test_2008_rates_come_from_2004_file():
    res = price_project(_one_bill_project(SYSTEM_2008), system_id=SYSTEM_2008,
                        profession="建筑工程")
    assert res.program_id == "jx-2004-fee"
    assert res.rate_source.replace("\\", "/").endswith("取费程序_江西2004.csv")
    assert "2017" not in res.rate_source


def test_2004_program_totals_are_parents_of_detail_rows():
    """费用文件是「父项在前、明细在后」：D 的基数引用 D2，必须按依赖求值而不是按行序。"""
    prog = fee_program.load_program_2004("建筑工程")
    out = fee_program.evaluate(prog, {"A": Decimal("10000"), "A1": Decimal("10000"),
                                      "B": Decimal("0"), "B1": Decimal("0"), "C": Decimal("0")})
    assert out.fee["D2"] > 0 and out.fee["D"] == out.fee["D2"] + out.fee["D3"]
    assert out.fee["F"] == out.fee["F1"] + out.fee["F2"]
    assert out.fee["H"] == out.fee["H1"] + out.fee["H2"]


# ── ② 2013：费项含规费，取不到 2017 定额价必须记账 ──────────────────
def test_2013_system_fee_keys_include_guifei_and_identity_closes():
    res = price_project(_one_bill_project(SYSTEM_2013), system_id=SYSTEM_2013,
                        profession="建筑工程")
    assert set(res.fee) >= {"分部分项", "措施", "其他", "规费", "税金", "总造价"}
    assert res.check() == Decimal("0.00")


def test_2013_records_missing_quota_with_reason_not_jumping_to_2004():
    """2017 定额无基价/消耗量 → 记 missing 并说明；不得改从 2004 库取价。"""
    res = price_project(_one_bill_project(SYSTEM_2013), system_id=SYSTEM_2013,
                        profession="建筑工程")
    assert res.missing, "取不到 2017 定额价必须记账"
    bill_code, quota_no, reason = res.missing[0]
    assert (bill_code, quota_no) == ("010101001001", "A1-1")
    assert "2017" in reason
    assert res.status == "缺定额价"
    assert res.labor == Decimal("0.00"), "不得拿 2004 基价顶上"


# ── ③ 2024：有增值税、无规费、状态待核实 ────────────────────────────
def test_2024_fee_has_vat_and_no_guifei():
    res = price_project(_one_bill_project(SYSTEM_2024), system_id=SYSTEM_2024,
                        profession="建筑工程")
    assert "增值税" in res.fee
    assert "规费" not in res.fee
    assert res.status == "待核实"
    assert res.check() == Decimal("0.00")


def test_2024_does_not_reinterpret_quota_numbers_via_2017():
    res = price_project(_one_bill_project(SYSTEM_2024), system_id=SYSTEM_2024,
                        profession="建筑工程")
    assert res.missing and "2024" in res.missing[0][2]


# ── ④ 混用必须失败 ────────────────────────────────────────────────
def test_price_rejects_when_project_system_disagrees():
    p = _one_bill_project(SYSTEM_2008)
    with pytest.raises((ValueError, MixedSystemError)):
        price_project(p, system_id=SYSTEM_2013, profession="建筑工程")


# ── ⑤ 求值器本身 ─────────────────────────────────────────────────
def test_expression_evaluator_handles_percent_and_parentheses():
    """K3 行的原文公式：(D+I)/(1+5.79%)*5.79%——百分号按分母 100 处理。"""
    zero = set()
    vals = {"D": Decimal("1000"), "I": Decimal("0")}
    val = fee_program._Expr("(D+I)/(1+5.79%)*5.79%",
                            lambda name: vals.get(name), zero).run()
    assert val == Decimal("1000") / (Decimal(1) + Decimal("0.0579")) * Decimal("0.0579")
    assert zero == set()


def test_expression_evaluator_records_unknown_variables():
    zero = set()
    val = fee_program._Expr("A + GJXM_CLF",
                            lambda name: {"A": Decimal("10")}.get(name), zero).run()
    assert val == Decimal("10")
    assert zero == {"GJXM_CLF"}
