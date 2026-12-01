# -*- coding: utf-8 -*-
"""材料价格来源与计价处理：定额价 / 信息价 / 主材认价 / 甲供 / 甲指定乙购。

计价处理规则（GB 50500 + 江西各版费用定额）：
  定额价        —— 基准价，用于算定额基价
  信息价        —— 按地区发布的当期价，差额进"材料价差"
  主材认价      —— 发包人签认价，直接替换材料单价（进综合单价）
  甲供材料      —— 材料费计入综合单价，但结算时**从造价中扣除**（或只计保管费）
  甲指定乙购    —— 计入造价，须注明品牌与价格来源（不得再计采购保管费）
"""
from __future__ import annotations

SOURCES = ("定额价", "信息价", "主材认价", "甲供材料", "甲指定乙购", "暂估价")

RULES = {
    "定额价": {"进综合单价": True, "进价差": False, "结算扣除": False, "需留痕": False},
    "信息价": {"进综合单价": False, "进价差": True, "结算扣除": False, "需留痕": True},
    "主材认价": {"进综合单价": True, "进价差": False, "结算扣除": False, "需留痕": True},
    "甲供材料": {"进综合单价": True, "进价差": False, "结算扣除": True, "需留痕": True},
    "甲指定乙购": {"进综合单价": True, "进价差": False, "结算扣除": False, "需留痕": True},
    "暂估价": {"进综合单价": True, "进价差": False, "结算扣除": False, "需留痕": True},
}


def classify(material: dict) -> dict:
    """判定材料的价格来源与计价处理。

    material = {"名称","单位","数量","定额价","信息价"(可选),"认价"(可选),
                "甲供":bool, "甲指乙购":bool, "暂估":bool, "品牌"}
    优先级：甲供 > 甲指乙购 > 主材认价 > 暂估 > 信息价 > 定额价
    """
    if material.get("甲供"):
        src = "甲供材料"
    elif material.get("甲指乙购"):
        src = "甲指定乙购"
    elif material.get("认价"):
        src = "主材认价"
    elif material.get("暂估"):
        src = "暂估价"
    elif material.get("信息价"):
        src = "信息价"
    else:
        src = "定额价"
    rule = RULES[src]
    base = float(material.get("定额价") or 0)
    qty = float(material.get("数量") or 0)
    used = base
    if src == "主材认价" or src == "甲指定乙购":
        used = float(material.get("认价") or base)
    elif src == "甲供材料":
        used = float(material.get("认价") or material.get("信息价") or base)
    elif src == "暂估价":
        used = float(material.get("认价") or base)
    elif src == "信息价":
        used = base          # 综合单价仍按定额价，差额走价差
    amt_in_price = round(used * qty, 2)
    diff = 0.0
    if src == "信息价":
        ip = float(material.get("信息价") or 0)
        diff = round((ip - base) * qty, 2)
    deduct = amt_in_price if rule["结算扣除"] else 0.0
    return {"材料": material.get("名称", ""), "单位": material.get("单位", ""),
            "数量": qty, "来源": src, "采用单价": round(used, 4),
            "进综合单价金额": amt_in_price if rule["进综合单价"] else 0.0,
            "价差": diff, "结算扣除": round(deduct, 2),
            "需留痕": rule["需留痕"], "品牌": material.get("品牌") or "",
            "提示": _tips(src)}


def _tips(src: str) -> str:
    return {
        "定额价": "按定额基准价，无需调整",
        "信息价": "综合单价仍用定额价，差额列入材料价差表（只计税）",
        "主材认价": "按发包人签认价直接替换，须附认价单",
        "甲供材料": "计入综合单价，结算时从造价中扣除（或只计保管费）",
        "甲指定乙购": "计入造价，须注明品牌与价格来源，不计采购保管费",
        "暂估价": "计入综合单价，结算按实际价调整",
    }.get(src, "")


def summarize(items: list) -> dict:
    rows = [classify(m) for m in items or []]
    return {"明细": rows,
            "进综合单价合计": round(sum(r["进综合单价金额"] for r in rows), 2),
            "价差合计": round(sum(r["价差"] for r in rows), 2),
            "结算扣除合计": round(sum(r["结算扣除"] for r in rows), 2),
            "来源分布": {s: sum(1 for r in rows if r["来源"] == s) for s in SOURCES
                         if any(r["来源"] == s for r in rows)}}


def main() -> int:
    items = [
        {"名称": "预拌混凝土 C30", "单位": "m3", "数量": 100, "定额价": 492.01, "信息价": 492.01},
        {"名称": "电梯", "单位": "台", "数量": 2, "定额价": 300000, "认价": 350000},
        {"名称": "钢筋", "单位": "t", "数量": 50, "定额价": 3276.74, "甲供": True, "认价": 4200},
        {"名称": "幕墙玻璃", "单位": "m2", "数量": 800, "定额价": 900, "甲指乙购": True, "认价": 1200,
         "品牌": "南玻"},
    ]
    r = summarize(items)
    for x in r["明细"]:
        print("  %-14s %-10s 采用%9.2f 进单价%12s 价差%10s 扣%12s %s"
              % (x["材料"][:12], x["来源"], x["采用单价"],
                 format(x["进综合单价金额"], ",.2f"), format(x["价差"], ",.2f"),
                 format(x["结算扣除"], ",.2f"), x["提示"][:22]))
    print("  进综合单价 %s｜价差 %s｜结算扣除 %s"
          % (format(r["进综合单价合计"], ",.2f"), format(r["价差合计"], ",.2f"),
             format(r["结算扣除合计"], ",.2f")))
    print("  来源分布", r["来源分布"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
