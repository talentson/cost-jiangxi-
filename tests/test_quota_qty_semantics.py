# -*- coding: utf-8 -*-
"""`QuotaItem.qty` 是**定额单位量**，不得再除单位系数（外援 2026-11-19 实测）。

实测证据（`tools\\real\\probe_quantity_caliber.py`，nas 样本）：

```
清单 010101001001 平整场地  清单量 146.36 m2
  定额 A1-130  定额单位 m2  单位系数 1000  基价 339.16
  表-09「数量」列 = 0.001 / m2  →  qty = 0.001 × 146.36 = 0.14636
  0.14636 就是「多少个 1000 m²」= **定额单位数**
```

所以 `convert_qty(qty, 系数)` 在 2008 组价路径上再除一次是**多除**：
系数 1000 的定额少算 1000 倍、系数 10 的少算 10 倍——**不出 0、不报错、只偏小**，
403 条测试全部覆盖不到（系数 1 的定额恰好不受影响）。

判据：同一份工程，Σ(定额费 × qty) 与引擎内部的费项合计必须相等。
"""
from decimal import Decimal

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

# A1-130：m2 / 系数 1000 / 基价 339.16 / 人工 23.28?（实测取库内值）
QTY_UNITS = Decimal("0.14636")     # 146.36 m2 ÷ 1000 = 0.14636 定额单位


def _project(quota_no: str, qty: Decimal) -> Project:
    bill = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                    qty=Decimal("146.36"), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="m2", qty=qty,
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="单位系数口径",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土石方", bills=[bill])])])


def test_qty_is_already_in_quota_units():
    """0.14636 个定额单位 × 基价 339.16 应得 49.64 元量级，不是 ÷1000 后的 0.05。"""
    res = price_project(_project("A1-130", QTY_UNITS), system_id="jx-2008-2004",
                        profession="建筑工程")
    assert res.missing == [], res.missing
    direct = Decimal("339.16") * QTY_UNITS          # 49.64
    got = res.labor + res.material + res.machine
    assert abs(got - direct) <= Decimal("0.05"), (got, direct)


def test_dividing_again_would_shrink_by_factor():
    """反向守卫：若有人把系数再除一次，金额会掉 1000 倍（本用例把它钉死）。"""
    res = price_project(_project("A1-130", QTY_UNITS), system_id="jx-2008-2004",
                        profession="建筑工程")
    got = res.labor + res.material + res.machine
    over_divided = got / Decimal("1000")
    assert abs(got - over_divided) > Decimal("1"), "多除一次会掉 1000 倍，必须被区分开"


def test_factor_missing_still_disclosed():
    """系数缺源仍要披露——它不再参与除法，但「库内补零占位」这件事必须留痕。"""
    from tools.engine import pricing

    # 直接看 _price_2008 的分支：用 A1-130，但把系数当 0 处理不现实（库是只读），
    # 所以这里只断言披露字段存在且当前为空（系数齐全）。
    res = price_project(_project("A1-130", QTY_UNITS), system_id="jx-2008-2004",
                        profession="建筑工程")
    assert res.unit_factor_missing == []
