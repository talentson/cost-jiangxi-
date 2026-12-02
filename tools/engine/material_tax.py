# -*- coding: utf-8 -*-
"""材料含税价 / 除税价换算与计税口径选择。

营改增口径（江西各版一致）：
  一般计税 —— 材料按**除税价**进综合单价，税前造价为不含税价，增值税 9%；
  简易计税 —— 材料按**含税价**进综合单价，税前造价为含税价，征收率 3%（+附加 0.36%）。

信息价发布的是**含税价**（`info_price.price`），税率在 `tax` 字段（13%/9%/3%…）。
    除税价 = 含税价 ÷ (1 + 税率)
    含税价 = 除税价 × (1 + 税率)
"""
from __future__ import annotations

import re

# 材料可抵扣进项税的「平均税率（综合扣税率）」——权威出处：
#   《关于调整江西省建设工程计价依据增值税税率的通知》赣建价〔2018〕1号（2018-05-01 起）
#   《关于重新调整江西省建设工程计价依据增值税税率的通知》赣建价〔2019〕1号（2019-04-01 起）
#
# 赣建价〔2019〕1号 表：材料种类 / 适用税率% / 平均税率%
#   砖、瓦、石灰、砂、土、石、商品水泥混凝土、自来水   3  → 3.01
#   苗木、原木、各类农业产品、图书、报纸、杂志        9  → 8.86
#   有色金属、不锈钢制品                            13 → 12.89
#   其它材料(设备)                                 13 → 12.75
#   其它材料费                                        — → 11.47
# 赣建价〔2018〕1号 表（上一版）：砂石/商品混凝土 3 → 3.03；其它材料 16 → 15.68
RATES_2019 = {
    "砂土石": 3.01, "商品混凝土": 3.01, "自来水": 3.01,
    "苗木农产品": 8.86, "有色金属": 12.89,
    "一般材料": 12.75, "其他材料费": 11.47, "机械": 9.09,
}
RATES_2018 = {
    "砂土石": 3.03, "商品混凝土": 3.03, "自来水": 3.03,
    "苗木农产品": 9.85, "有色金属": 15.86,
    "一般材料": 15.68, "其他材料费": 14.12, "机械": 10.0,
}
COMPOSITE_RATES = dict(RATES_2019)
COMPOSITE_RATES["商品混凝土(一般计税)"] = 12.75
DEFAULT_RATES = COMPOSITE_RATES


# 商品混凝土税制切换时点（依据信息价库 tax 字段实测）：
#   2026-09 期：13% 共 455 条、3% 仅 22 条 → 当前已按一般计税 13%（综合 12.75%）
#   早期期次：3% 为主 → 简易征收（综合 3.03%）
CONCRETE_GENERAL_SINCE = "2024-01"
# 平均税率版本切换（赣建价〔2019〕1号自 2019-04-01 起替代〔2018〕1号）
RATE_VERSION_SINCE = "2019-04"


def rates_of(period: str = "") -> dict:
    """按期间返回适用的平均税率表（2019-04 前用 2018 版）。"""
    if period and str(period) < RATE_VERSION_SINCE:
        return dict(RATES_2018)
    return dict(RATES_2019)


def concrete_rate(period: str = "", forced: str = "") -> tuple[float, str]:
    """按期间取商品混凝土综合税率，返回 (税率, 依据)。"""
    if forced == "简易":
        return COMPOSITE_RATES["商品混凝土"], "指定简易征收"
    if forced == "一般":
        return COMPOSITE_RATES["商品混凝土(一般计税)"], "指定一般计税"
    if period and str(period) >= CONCRETE_GENERAL_SINCE:
        return (COMPOSITE_RATES["商品混凝土(一般计税)"],
                "期间 %s ≥ %s，按一般计税" % (period, CONCRETE_GENERAL_SINCE))
    return (COMPOSITE_RATES["商品混凝土"],
            "期间 %s 按简易征收" % (period or "未知"))


def composite_rate(kind: str, period: str = "") -> float:
    """取某类材料的综合税率（混凝土按期间自动切换）。"""
    if kind.startswith("商品混凝土") and period:
        return concrete_rate(period)[0]
    return float(COMPOSITE_RATES.get(kind, COMPOSITE_RATES["一般材料"]))


def parse_rate(tax) -> float:
    """从「13%」「3.03」「/13%」等写法取百分数；空值按一般材料综合税率。"""
    m = re.search(r"(\d+(?:\.\d+)?)", str(tax or ""))
    return float(m.group(1)) if m else COMPOSITE_RATES["一般材料"]


def ex_tax(price_incl: float, tax) -> float:
    """含税价 → 除税价。"""
    r = parse_rate(tax)
    if r <= 0:
        return round(float(price_incl or 0), 4)
    return round(float(price_incl or 0) / (1 + r / 100.0), 4)


def in_tax(price_excl: float, tax) -> float:
    """除税价 → 含税价。"""
    r = parse_rate(tax)
    return round(float(price_excl or 0) * (1 + r / 100.0), 4)


def pick_price(price_incl: float, tax, tax_mode: str = "一般计税") -> dict:
    """按计税方式选口径：一般计税用除税价，简易计税用含税价。"""
    r = parse_rate(tax)
    ex = ex_tax(price_incl, tax)
    use_excl = str(tax_mode).startswith("一般")
    return {"含税价": round(float(price_incl or 0), 4),
            "除税价": ex, "税率": r,
            "采用": "除税价" if use_excl else "含税价",
            "采用单价": ex if use_excl else round(float(price_incl or 0), 4),
            "说明": "%s：%s（税率 %g%%）" % (tax_mode, "除税价" if use_excl else "含税价", r)}


def summarize(items: list, tax_mode: str = "一般计税") -> dict:
    """批量换算：items = [{"名称","单位","含税价","税率","数量"}]"""
    rows, total_incl, total_excl, total_used = [], 0.0, 0.0, 0.0
    for it in items or []:
        p = pick_price(it.get("含税价"), it.get("税率"),
                       it.get("计税方式") or tax_mode)
        qty = float(it.get("数量") or 0)
        amt_incl = round(p["含税价"] * qty, 2)
        amt_excl = round(p["除税价"] * qty, 2)
        amt_used = round(p["采用单价"] * qty, 2)
        total_incl += amt_incl
        total_excl += amt_excl
        total_used += amt_used
        rows.append({"材料": it.get("名称", ""), "单位": it.get("单位", ""), "数量": qty,
                     **p, "含税金额": amt_incl, "除税金额": amt_excl, "采用金额": amt_used})
    return {"明细": rows, "含税合计": round(total_incl, 2),
            "除税合计": round(total_excl, 2), "采用合计": round(total_used, 2),
            "计税方式": tax_mode,
            "税差": round(total_incl - total_excl, 2)}


def tax_base_note(tax_mode: str) -> str:
    return ("简易计税：税基含税（不除税），征收率 3% + 附加 0.36%"
            if str(tax_mode) == "简易计税" else
            "一般计税：税基为不含税造价，增值税 9%")


def main() -> int:
    print("=== 综合税率表（计价口径）===")
    for k, v in COMPOSITE_RATES.items():
        print("   %-22s %g%%" % (k, v))
    print("=== 商品混凝土按期切换 ===")
    for per in ("2018-06", "2023-06", "2026-09"):
        r, why = concrete_rate(per)
        print("   %-8s 综合税率 %g%%  （%s）" % (per, r, why))
    print("=== 含税↔除税 ===")
    for p, t in ((100, "12.75"), (100, "3.03"), (100, "9.09"), (100, 13), (5000, "12.75")):
        print("   含税 %8.2f 税率 %-4s → 除税 %8.4f" % (p, t, ex_tax(p, t)))
    print("=== 两计税口径对比 ===")
    items = [{"名称": "钢筋", "单位": "t", "数量": 10, "含税价": 5000, "税率": "12.75"},
             {"名称": "混凝土", "单位": "m3", "数量": 100, "含税价": 467.33, "税率": "3.03"}]
    for mode in ("一般计税", "简易计税"):
        r = summarize(items, mode)
        print("   %-6s 含税 %12s 除税 %12s 采用 %12s"
              % (mode, format(r["含税合计"], ",.2f"), format(r["除税合计"], ",.2f"),
                 format(r["采用合计"], ",.2f")))
        print("          ", tax_base_note(mode))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
