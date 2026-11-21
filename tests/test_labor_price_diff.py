# -*- coding: utf-8 -*-
"""人工价差最小实现（Chief 2026-11-19 派）：定额人工单价 → 市场人工单价，其余不动。

做法：`labor_price=(定额单价, 市场单价)`，只对**人工费**乘 `市场/定额`，
材料、机械、含量、挂接一律不动。

判据（Chief 给的四条）：
  ① 人工费倍数 = 市场/定额（本件 60/23.5 = 2.55319…）
  ② 替换后层2 人工应 ≈ 64,910.94（**待核**：本条由「倍数 × 层1」推不出来，见报告）
  ③ 系数 = 1 的算例（园林 231／桩基 A2-10／金属结构 A6-126）人工也必须变
  ④ 反向：倍数改成 1.0，人工合计必须退回层1 值
"""
from decimal import Decimal

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project(quota_no: str, qty: str = "1", unit: str = "t") -> Project:
    bill = BillItem(code="010101001001", name="示例", feature="", unit=unit,
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="人工价差算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土建", bills=[bill])])])


def test_labor_ratio_applies_to_labor_only():
    base = price_project(_project("A6-29"), system_id="jx-2008-2004", profession="建筑工程")
    priced = price_project(_project("A6-29"), system_id="jx-2008-2004", profession="建筑工程",
                           labor_price=(Decimal("23.5"), Decimal("60")))
    ratio = Decimal("60") / Decimal("23.5")
    assert priced.labor == (base.labor * ratio).quantize(Decimal("0.01"))
    assert priced.material == base.material, "材料不得被人工调整带动"
    assert priced.machine == base.machine, "机械不得被人工调整带动"
    assert priced.labor_ratio == ratio


def test_reverse_factor_one_restores_base():
    base = price_project(_project("A6-29"), system_id="jx-2008-2004", profession="建筑工程")
    same = price_project(_project("A6-29"), system_id="jx-2008-2004", profession="建筑工程",
                         labor_price=(Decimal("23.5"), Decimal("23.5")))
    assert same.labor == base.labor
    assert same.labor_ratio == Decimal("1")


def test_factor_one_quotas_also_change():
    """系数 = 1 的定额（A6-126 金属结构）人工也必须变——人工单价是全局的。"""
    base = price_project(_project("A6-126"), system_id="jx-2008-2004",
                         profession="金属结构制作安装工程")
    priced = price_project(_project("A6-126"), system_id="jx-2008-2004",
                           profession="金属结构制作安装工程",
                           labor_price=(Decimal("23.5"), Decimal("60")))
    assert priced.labor > base.labor, (base.labor, priced.labor)
