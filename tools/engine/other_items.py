# -*- coding: utf-8 -*-
"""其他项目费：暂列金额 / 暂估价 / 计日工 / 总承包服务费，按 GB 50500 口径分别处理。

口径要点：
  暂列金额      —— 发包人掌握，计入签约合同价、**不参与取费**（只计税），结算按实调整；
  材料暂估价    —— 计入综合单价（材料费里），不再单列，但要标注"暂估"；
  专业工程暂估价 —— 单独列项，**计税基数中扣除**（2024 口径明确）；
  计日工        —— 按签证，参与计税；
  总承包服务费  —— 按分包工程造价 × 费率（或按招标文件约定），参与计税。
"""
from __future__ import annotations

KINDS = ("暂列金额", "材料暂估价", "专业工程暂估价", "计日工", "总承包服务费", "其他")


def build(items: list) -> dict:
    """items = [{"类别": "暂列金额"|…, "名称", "金额"|"基数"+"费率", "是否计税", "备注"}]"""
    out, total, taxable, deduct = [], 0.0, 0.0, 0.0
    for it in items or []:
        kind = str(it.get("类别") or "其他").strip()
        if kind not in KINDS:
            kind = "其他"
        if it.get("金额") is not None:
            amt = round(float(it.get("金额") or 0), 2)
            calc = "直接金额"
        else:
            base = float(it.get("基数") or 0)
            rate = float(it.get("费率") or 0)
            amt = round(base * rate / 100.0, 2)
            calc = "%g × %g%%" % (base, rate)
        # 暂列金额只计税、不参与取费基数；专业工程暂估价计税时扣除
        taxable_flag = bool(it.get("是否计税", kind not in ("材料暂估价",)))
        if kind == "专业工程暂估价":
            deduct += amt
        if taxable_flag:
            taxable += amt
        total += amt
        out.append({"类别": kind, "名称": it.get("名称") or kind, "金额": amt,
                    "计算式": calc, "计税": taxable_flag,
                    "计税扣除": kind == "专业工程暂估价",
                    "备注": it.get("备注") or ""})
    return {"明细": out, "合计": round(total, 2),
            "参与计税部分": round(taxable, 2),
            "计税时扣除": round(deduct, 2),
            "说明": {
                "暂列金额": "发包人掌握，计入合同价，结算按实调整，不参与取费",
                "材料暂估价": "计入综合单价材料费，不单列",
                "专业工程暂估价": "单独列项，计税基数中扣除",
                "计日工": "按签证，参与计税",
                "总承包服务费": "按分包造价×费率，参与计税",
            }}


def provision_summary(materials_provisional: list) -> dict:
    """材料暂估价汇总（仅作台账，不进其他项目费）。"""
    rows = []
    for m in materials_provisional or []:
        qty = float(m.get("数量") or 0)
        price = float(m.get("暂估单价") or 0)
        rows.append({"材料": m.get("名称", ""), "单位": m.get("单位", ""),
                     "数量": qty, "暂估单价": price,
                     "暂估金额": round(qty * price, 2),
                     "品牌/来源": m.get("品牌") or m.get("来源") or ""})
    return {"明细": rows, "合计": round(sum(r["暂估金额"] for r in rows), 2),
            "说明": "材料暂估已含在综合单价的材料费内，此处仅作台账"}


def main() -> int:
    items = [
        {"类别": "暂列金额", "名称": "不可预见费", "金额": 500000},
        {"类别": "专业工程暂估价", "名称": "弱电工程", "金额": 300000},
        {"类别": "计日工", "名称": "零星用工", "金额": 20000},
        {"类别": "总承包服务费", "名称": "总包管理", "基数": 2000000, "费率": 3},
    ]
    r = build(items)
    for x in r["明细"]:
        print("  %-14s %-10s %12s  计税=%s 扣除=%s  %s"
              % (x["类别"], x["名称"], format(x["金额"], ",.2f"),
                 x["计税"], x["计税扣除"], x["计算式"]))
    print("  合计 %s｜参与计税 %s｜计税扣除 %s"
          % (format(r["合计"], ",.2f"), format(r["参与计税部分"], ",.2f"),
             format(r["计税时扣除"], ",.2f")))
    print("=== 材料暂估台账 ===")
    p = provision_summary([{"名称": "电梯", "单位": "台", "数量": 2, "暂估单价": 350000, "品牌": "待定"},
                           {"名称": "幕墙", "单位": "m2", "数量": 800, "暂估单价": 1200}])
    for x in p["明细"]:
        print("  %-8s %g%s × %s = %s  %s" % (x["材料"], x["数量"], x["单位"],
              format(x["暂估单价"], ",.2f"), format(x["暂估金额"], ",.2f"), x["品牌/来源"]))
    print("  合计 %s" % format(p["合计"], ",.2f"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
