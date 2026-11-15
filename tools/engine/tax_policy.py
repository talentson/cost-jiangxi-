# -*- coding: utf-8 -*-
"""增值税算法（按年度计算规则参数化）—— 设计稿 §2 的可执行原型。

设计来源：`out/design/2026-11-10_商品砼换算与增值税算法设计_v0.2.md` §2。

要点（都是设计稿里写明的，不是这里临时决定的）：
1. **2013 与 2024 是两条公式**：
   - 2013 口径：含税直接费 + 进项税额单列抵扣 → `LEGACY_DEDUCT_INPUT`；
   - 2024 口径：不含税基价 × 税率，并扣 (3.2) 专业工程暂估价 → `MODERN_EXCL_ESTIMATE`。
2. **税率按政策生效日查表**，禁止写死 9%：一般计税 11%（2016-05-01）→10%（2018-05-01）→9%（2019-04-01）；
   简易 3% + 附加税（市区 0.36 / 县城镇 0.30 / 不在 0.18）。
3. **总造价三态**：未下浮 / 命中已登记下浮系数（依据待核实）/ 未解释；
   2026-11-10 的 660 万误判就是「比值≠税率」直接判混口径造成的。

本模块只做「算法与查表」，不读库、不写盘；政策表的落库由引擎侧迁移负责。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

D = Decimal
TWO = D("0.01")


def _q(x: Decimal) -> Decimal:
    return x.quantize(TWO, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Policy:
    regime: str            # '2013' | '2024'
    tax_method: str        # '一般计税' | '简易计税'
    effective_from: str    # 'YYYY-MM-DD'
    effective_to: str | None
    output_rate: Decimal | None   # 一般计税销项率（%）
    levy_rate: Decimal | None     # 简易征收率（%）
    surtax_by_location: dict[str, Decimal]  # 简易附加税（%）
    mgmt_multiplier: Decimal | None         # 简易管理费修正（1.0217）
    base_rule: str         # 'LEGACY_DEDUCT_INPUT' | 'MODERN_EXCL_ESTIMATE'
    material_price_basis: str  # 'TAX_INCLUDED' | 'TAX_EXCLUDED'
    source: str


_LOC = ("市区", "县城镇", "不在市区县城镇")


# 政策表：新增/改口径只改这里，不动算法。
POLICIES: list[Policy] = [
    # ---- 2024 口径（赣建城镇〔2025〕50号，2026-03-01 起执行；税率随国家政策） ----
    Policy("2024", "一般计税", "2019-04-01", None, D("9"), None, {}, None,
           "MODERN_EXCL_ESTIMATE", "TAX_EXCLUDED",
           "赣建城镇〔2025〕50号附件3(二)；财税〔2019〕39号 9%"),
    Policy("2024", "一般计税", "2018-05-01", "2019-03-31", D("10"), None, {}, None,
           "MODERN_EXCL_ESTIMATE", "TAX_EXCLUDED", "财税〔2018〕32号 10%"),
    Policy("2024", "一般计税", "2016-05-01", "2018-04-30", D("11"), None, {}, None,
           "MODERN_EXCL_ESTIMATE", "TAX_EXCLUDED", "财税〔2016〕36号 11%"),
    Policy("2024", "简易计税", "2016-05-01", None, None, D("3"),
           {"市区": D("0.36"), "县城镇": D("0.30"), "不在市区县城镇": D("0.18")},
           None, "MODERN_EXCL_ESTIMATE", "TAX_EXCLUDED",
           "赣建城镇〔2025〕50号附件3 简易表；附加税并入增值税"),

    # ---- 2013 口径（江西 2017 费用定额；2026-03-01 废止） ----
    Policy("2013", "一般计税", "2019-04-01", None, D("9"), None, {}, None,
           "LEGACY_DEDUCT_INPUT", "TAX_INCLUDED",
           "out/取费程序_江西2017.csv 增值税(销项税额) 9；赣建价〔2019〕1号"),
    Policy("2013", "一般计税", "2018-05-01", "2019-03-31", D("10"), None, {}, None,
           "LEGACY_DEDUCT_INPUT", "TAX_INCLUDED", "财税〔2018〕32号 10%"),
    Policy("2013", "一般计税", "2016-05-01", "2018-04-30", D("11"), None, {}, None,
           "LEGACY_DEDUCT_INPUT", "TAX_INCLUDED", "财税〔2016〕36号 11%"),
    Policy("2013", "简易计税", "2016-05-01", None, None, D("3"),
           {"市区": D("0.36"), "县城镇": D("0.30"), "不在市区县城镇": D("0.18")},
           D("1.0217"), "LEGACY_DEDUCT_INPUT", "TAX_INCLUDED",
           "江西2017费用定额：简易管理费×1.0217，附加税并入增值税"),
]


def resolve_policy(regime: str, tax_method: str, on: str | date, location: str = "市区") -> Policy:
    """按（体系, 计税方式, 生效日）取政策；找不到 = 显式失败，不猜。"""
    if location not in _LOC:
        raise ValueError(f"纳税人所在地非法：{location}（应∈{_LOC}）")
    day = on if isinstance(on, str) else on.isoformat()
    for p in POLICIES:
        if p.regime != regime or p.tax_method != tax_method:
            continue
        if day >= p.effective_from and (p.effective_to is None or day <= p.effective_to):
            return p
    raise LookupError(f"无适用税率政策：regime={regime} tax={tax_method} on={day}")


def vat_rate(p: Policy, location: str = "市区") -> Decimal:
    """税率（%）：一般计税=销项率；简易=征收率+附加税。"""
    if p.tax_method == "一般计税":
        assert p.output_rate is not None
        return p.output_rate
    assert p.levy_rate is not None
    return p.levy_rate + p.surtax_by_location[location]


def compute_vat(*, regime: str, tax_method: str, on: str, location: str = "市区",
                division: Decimal | str = "0", measures: Decimal | str = "0",
                other: Decimal | str = "0", special_estimate: Decimal | str = "0",
                legacy_items: dict[str, Decimal | str] | None = None) -> dict:
    """算一条口径下的增值税与总造价。

    - 2024（MODERN_EXCL_ESTIMATE）：base = division+measures+other − special_estimate；
    - 2013（LEGACY_DEDUCT_INPUT）：base = 各项合计 − 进项税额（legacy_items 的
      `materials/machines/total_measures/management` 的税额合计由调用方给 `input_tax`）。
    """
    p = resolve_policy(regime, tax_method, on, location)
    rate = vat_rate(p, location)
    if p.base_rule == "MODERN_EXCL_ESTIMATE":
        base = D(str(division)) + D(str(measures)) + D(str(other)) - D(str(special_estimate))
    else:
        it = legacy_items or {}
        add_keys = ("direct", "unit_measures", "unpriced_materials", "total_measures",
                    "management", "profit", "price_diff", "other", "fees")
        if "input_tax" not in it:
            raise KeyError("2013 口径缺 input_tax（进项税额，正数表示从基数扣除）")
        base = sum((D(str(it.get(k, "0"))) for k in add_keys), D("0")) - D(str(it["input_tax"]))
        base = base + D(str(it.get("estimate", "0"))) - D(str(it.get("subcontract", "0")))
    vat = _q(base * rate / D("100"))
    total = _q(base) + vat
    return {
        "regime": regime, "tax_method": tax_method, "location": location,
        "policy": p.effective_from, "base_rule": p.base_rule,
        "base": _q(base), "rate": rate, "vat": vat, "total": total,
        "source": p.source,
    }


def total_state(table_total: Decimal | str, base: Decimal | str, rate: Decimal | str,
                registered_discount: Decimal | str | None = None,
                tol: Decimal | str = TWO) -> dict:
    """总造价三态判定：NO_DISCOUNT / DISCOUNT_APPLIED / DISCOUNT_UNEXPLAINED。

    规则（设计稿 §2.4）：
      E0 = base × (1+rate)；|表列−E0|≤tol ⇒ NO_DISCOUNT；
      表列/E0 == 已登记系数 ⇒ DISCOUNT_APPLIED（依据待核实，不算缺陷）；
      其余 ⇒ DISCOUNT_UNEXPLAINED（真异常，才报缺陷）。
    """
    t = D(str(table_total))
    b = D(str(base))
    r = D(str(rate))
    tol = D(str(tol))
    e0 = _q(b * (D("1") + r / D("100")))
    if abs(t - e0) <= tol:
        return {"state": "NO_DISCOUNT", "e0": e0, "ratio": D("1")}
    if registered_discount is not None:
        coef = D(str(registered_discount))
        expect = _q(e0 * coef)
        if abs(t - expect) <= tol:
            return {"state": "DISCOUNT_APPLIED", "e0": e0, "ratio": (t / e0),
                    "coef": coef, "expect": expect, "basis": "待核实"}
    return {"state": "DISCOUNT_UNEXPLAINED", "e0": e0, "ratio": (t / e0)}


__all__ = ["Policy", "POLICIES", "resolve_policy", "vat_rate", "compute_vat", "total_state"]
