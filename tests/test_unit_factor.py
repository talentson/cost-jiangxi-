# -*- coding: utf-8 -*-
"""Task 7：单位系数必须在导入侧折算、引擎不得再除（先红后绿）。

背景（2026-11-17 计划 Task 7；2026-11-19 / 11-22 两次更正）：
  基价表里的「基价」是**每定额单位**的价，而定额单位是「清单单位 × 单位系数」，
  例如 A1-1 人工平整场地：清单单位 m2、单位系数 100 → 基价 238.53 是每 **100 m²**。
  `attach_quotas.attach_pairs` 把 `QuotaItem.qty` 设成 `清单量 × 表-09 含量`
  （含量 = 每清单单位的定额单位数），即**定额单位量**；引擎直接乘基价，**不再除单位系数**。

要守住的两件事：
  ① 单位系数只在导入侧折算一次：100 m²、系数 100 → 定额量 1.00，金额 238.53；
     若引擎再除得 2.39（1/100），若漏折算得 23853（100 倍）。
  ② 系数缺源（0/空）不得按 0 除、也不得静默按 1：必须记 `factor_missing` 供上层披露。
"""
import os
from decimal import Decimal

import pytest

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(WS, "out", "sjms_quota.sqlite")

# A1-1 人工平整场地：m2 / 单位系数 100 / 基价 238.53（每 100 m²）；A6-29 钢梯：t / 系数 1 / 基价 5246.48
QUOTA_A11 = "A1-1"
QUOTA_A629 = "A6-29"


def _project(bill_qty: str, quota_no: str, quota_qty: str) -> Project:
    bill = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                    qty=Decimal(bill_qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="", qty=Decimal(quota_qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="单位系数算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土石方", bills=[bill])])])


# ------------------------------------------------ 量的语义（convert_qty 已删除）
# 2026-11-19 Chief 裁决删除 `convert_qty`：`QuotaItem.qty` 本身就是定额单位量，
# 再除单位系数会 56/56 条按系数偏小且不报错。原「纯函数」四条（除一次/系数 1 透明/
# 系数缺源/小量不抹零）随之作废——它们验的是一个不该存在的函数。
# 语义改由下面两条端到端用例守：小量不归零、系数≠1 不被多除。
def test_small_quota_quantity_is_not_rounded_to_zero():
    """量小于 0.01 定额单位时不得被抹成 0（真缺陷，2026-11-19 实测）。

    A1-100 正铲挖掘机挖土：m3、单位系数 1000、基价 1698.37（每 1000 m³）。
    qty = 0.001 定额单位时金额必须是 1.70 量级，不许 0.00 而 `missing` 为空——
    那是**静默归零**，比报错更危险。
    """
    res = price_project(_project("0.001", "A1-100", "0.001"), system_id="jx-2008-2004",
                        profession="机械大型土石方工程")
    assert res.missing == [], res.missing
    assert res.machine > 0, res.machine


def test_small_quantity_yields_nonzero_amount_end_to_end():
    """端到端：1 m³ 的 A1-100 必须出价，不许 0.00。"""
    res = price_project(_project("1", "A1-100", "1"), system_id="jx-2008-2004",
                        profession="机械大型土石方工程")
    assert res.missing == [], res.missing
    assert res.machine > 0, ("机械费被抹成 0", res.machine)


# ---------------------------------------------------------------- 端到端
pytestmark_db = pytest.mark.skipif(not os.path.exists(DB), reason="缺 out/sjms_quota.sqlite")


@pytestmark_db
def test_amount_uses_quota_unit_not_hundred_times():
    """`QuotaItem.qty` 是**定额单位量**：A1-1 系数 100，100 m² 应传 qty=1.00 → 238.53。

    2026-11-19 更正：本用例最初传 qty=100（把「清单量×含量」按清单单位存），
    并断言引擎会 ÷100。那正是引擎当时的规则——**用引擎的规则当期望值，是穿判据外衣的同义反复**
    （测试侧点名过）。按源件口径（表-09「数量」列 = 每清单单位的定额单位数），
    定额单位量由导入侧算出，引擎不得再除。
    """
    result = price_project(_project("100", QUOTA_A11, "1"),
                           system_id="jx-2008-2004", profession="建筑工程")
    assert result.fee["A1"] == Decimal("238.53"), result.fee
    assert result.fee["A"] == Decimal("238.53"), result.fee


@pytestmark_db
def test_factor_one_keeps_full_quantity():
    """A6-29：系数 1，清单量 2、含量 1 → 人工 744.48 × 2 = 1488.96（没有被多除）。"""
    result = price_project(_project("2", QUOTA_A629, "2"),
                           system_id="jx-2008-2004", profession="建筑工程")
    assert result.fee["A1"] == Decimal("1488.96"), result.fee


@pytestmark_db
def test_factor_applied_exactly_once_end_to_end():
    """量的口径唯一：`qty` 已是定额单位量，引擎**不得**再除系数（2026-11-19 更正）。

    实测锚（源件口径）：A1-130 系数 1000，qty 0.14636 × 基价 339.16 = 49.64；
    再除 1000 得 0.05 —— 56/56 条倍数恒等于系数，合计掉一半且**不报错**。
    另外断言 pricing **不回填** `quota.amount`——回填等于给上层第二次乘系数的机会。
    """
    project = _project("100", QUOTA_A11, "1")     # 100 m² ÷ 系数 100 = 1.00 定额单位
    result = price_project(project, system_id="jx-2008-2004", profession="建筑工程")
    got = result.fee["A"]
    assert got == Decimal("238.53"), got
    assert got != Decimal("2.39"), "多除一次（1/100）"
    assert got != Decimal("23853.00"), "把定额单位量当清单单位量（100 倍）"
    assert project.units[0].sections[0].bills[0].quotas[0].amount == Decimal("0"), \
        "pricing 不得回填子目金额，否则上层可能再乘一次系数"
