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

# 计价内材料用「综合税率」（含附加、考虑可抵扣），不是名义增值税率
#   一般材料 12.75%（≠13%）、砂土石/简易征收品目 3.03%（≠3%）、机械 9.09%
# 商品混凝土：传统按 3.03%（简易征收）；2024 年后部分地区/企业改一般计税 12.75%
COMPOSITE_RATES = {
    "一般材料": 12.75,
    "砂土石": 3.03,
    "商品混凝土": 3.03,
    "商品混凝土(一般计税)": 12.75,
    "机械": 9.09,
    "其他": 12.75,
}
DEFAULT_RATES = COMPOSITE_RATES


def composite_rate(kind: str) -> float:
    """取某类材料的综合税率。"""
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
