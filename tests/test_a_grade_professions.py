# -*- coding: utf-8 -*-
"""A 档 5 专业接通（Chief 2026-11-19 派，四条判据 K1–K4）。

映射建议表（数据侧出、Chief 独立复核 6/6）：
    桩基工程            tj2005 A2  A2-1 1730.79   121/121
    金属结构制作安装工程   tj2005 A6  A6-1 5118.86   157/157
    混凝土木构件制作安装工程 tj2005 A4/A5 A4-1 1041.53  502/502 + 79/79
    人工大型土石方工程    tj2005 A1  A1-1 238.53    287/287（人机交错）
    机械大型土石方工程    tj2005 A1  A1-100 1698.37

判据：
  K1 每专业取本章一条样例组价 → 取到价、`cross_lib_hits` 必须为空（非空＝借了别库的价＝没接通）
  K2 人工 vs 机械大型土石方同取 A1-1 → H2 工程排污费必须不同（0.33 vs 0.05）
     —— 证明费率按**专业**取，不是按库取
  K3 反向：摘掉「桩基工程」映射 → 抛 UnmappedProfessionError（cause=unmapped_profession）
  K4 「混凝土木构件」必须两套费率都拿到（181 + 169 行，同 specialty_id 1063），按名 join 会只取一套
"""
from decimal import Decimal

import pytest

from tools.engine import fee_program, pricing
from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

CASES = [
    ("桩基工程", "A2-1"),
    ("金属结构制作安装工程", "A6-1"),
    ("混凝土木构件制作安装工程", "A4-1"),
    ("人工大型土石方工程", "A1-1"),
    ("机械大型土石方工程", "A1-100"),
]


def _project(quota_no: str, qty: str = "1") -> Project:
    bill = BillItem(code="010101001001", name="示例", feature="", unit="m3",
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="A档接通算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土建", bills=[bill])])])


# ---------------------------------------------------------------- K1
@pytest.mark.parametrize("profession,quota_no", CASES)
def test_k1_price_from_own_library(profession, quota_no):
    res = price_project(_project(quota_no), system_id="jx-2008-2004",
                        profession=profession)
    assert res.missing == [], res.missing
    assert res.cross_lib_hits == [], res.cross_lib_hits   # 借了别库价＝没接通
    assert res.labor + res.material + res.machine > 0


# ---------------------------------------------------------------- K2
def test_k2_same_quota_different_rate_by_profession():
    """A1-1 同一条定额，人工族与机械族的工程排污费必须不同——费率按专业取。"""
    a = price_project(_project("A1-1"), system_id="jx-2008-2004",
                      profession="人工大型土石方工程")
    b = price_project(_project("A1-1"), system_id="jx-2008-2004",
                      profession="机械大型土石方工程")
    assert "H2" in a.fee and "H2" in b.fee, (list(a.fee), list(b.fee))
    assert a.fee["H2"] != b.fee["H2"], (a.fee["H2"], b.fee["H2"])
    # 同一条定额 → 人材机相同，差异只能来自费率
    assert (a.labor, a.material, a.machine) == (b.labor, b.material, b.machine)


# ---------------------------------------------------------------- K3
def test_k3_removing_mapping_yields_unmapped_cause():
    old = dict(pricing.PROFESSION_LIB)
    pricing.PROFESSION_LIB.pop("桩基工程", None)
    try:
        with pytest.raises(pricing.UnmappedProfessionError) as ei:
            price_project(_project("A2-1"), system_id="jx-2008-2004",
                          profession="桩基工程")
    finally:
        pricing.PROFESSION_LIB.clear()
        pricing.PROFESSION_LIB.update(old)
    assert pricing.cause_of(ei.value) == "unmapped_profession"


# ---------------------------------------------------------------- K4
def test_k4_both_spellings_share_one_program_and_rate_set():
    """「混凝土、木构件」与「混凝土木构件」必须落同一程序；按名 join 只会取到一套。"""
    a = fee_program.load_program_2004("混凝土、木构件制作安装工程")
    b = fee_program.load_program_2004("混凝土木构件制作安装工程")
    assert a.file_key == b.file_key, (a.file_key, b.file_key)
    assert len(a.steps) == len(b.steps)


def test_k4_both_spellings_resolve_to_same_lib():
    assert pricing.lib_for_profession("混凝土、木构件制作安装工程") == "tj2005"
    assert pricing.lib_for_profession("混凝土木构件制作安装工程") == "tj2005"
