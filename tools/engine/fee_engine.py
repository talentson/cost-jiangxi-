# -*- coding: utf-8 -*-
"""取费引擎：按专业取费用定额费率（2017 版 104 条），支持 2017 / 2024 两种口径。

2017 口径（本表）：总价措施费（安全文明环保+临时设施）、企业管理费、利润、规费（社保/公积金/排污）、
                  附加税、税金，基数均为「定额人工费」。
2024 口径（赣建城镇〔2025〕50号）：无独立规费（并入人工费调整）；措施费拆安全生产/文明施工/
                  环境保护/临时设施四项；一般计税管理费=管理费+附加税；简易计税管理费×1.0217；
                  增值税基数扣专业工程暂估价。
"""
from __future__ import annotations

import os
import sqlite3

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
FEE_DB = os.path.join(ROOT, "gbq4_fee_rates.sqlite")

MAJORS = ("建筑工程", "装饰工程", "安装工程", "市政建筑工程", "市政安装工程", "桩基工程",
          "金属构件制安工程", "建筑工程大型机械土石方及单独土石方工程",
          "市政工程大型机械土石方及单独土石方工程")


def load_rates(major: str, version: str = "2017") -> dict:
    """取某专业的费率表：{类别: [(项目, 费率), …]}。"""
    if not os.path.isfile(FEE_DB):
        return {}
    con = sqlite3.connect(f"file:{FEE_DB}?mode=ro", uri=True)
    try:
        # 专业费率 + 「全部专业」费率（税金/附加税在「全部专业」里），两者合并
        rows = con.execute(
            "SELECT category, item, base, rate, ifnull(tier,'') FROM fee_rate "
            "WHERE major IN (?, '全部专业') AND version=? ORDER BY category, id",
            (major, version)).fetchall()
    finally:
        con.close()
    out: dict = {}
    for cat, item, base, rate, tier in rows:
        it = {"项目": item, "基数": base, "费率": float(rate)}
        if tier:
            it["地区"] = tier
        out.setdefault(cat, []).append(it)
    return out


def compute_2017(labor: float, major: str, *, tax_mode: str = "一般计税",
                 machinery: float = 0.0, region: str = "在市区",
                 other: float = 0.0, tax_rate_override: float | None = None) -> dict:
    """2017 口径取费。

    关键：费率表的 base 字段决定基数，不能一律用人工费——
      · 「定额人工费」            → labor
      · 「定额人工费 + 定额机械费」→ labor + machinery（规费）
      · 「不含进项税税前工程总造价」→ 税前造价（增值税一般计税）
      · 「含进项税税前 工程总造价」→ 税前造价（增值税简易计税）
    """
    r = load_rates(major, "2017")
    if not r:
        return {"状态": "无费率", "专业": major}
    steps: list = []

    def base_of(b: str) -> float:
        b = (b or "").strip()
        if "机械" in b:
            return round(labor + machinery, 2)
        if "造价" in b:
            return None          # 需第二轮（税前造价）才能算
        return round(labor, 2)

    def take(cat: str) -> float:
        s = 0.0
        for it in r.get(cat, []):
            b = base_of(it["基数"])
            if b is None:
                continue
            if cat == "税金" and it.get("地区") and it["地区"] != region:
                continue
            amt = round(b * it["费率"] / 100.0, 2)
            s += amt
            steps.append({"类别": cat, "项目": it["项目"], "基数名称": it["基数"],
                          "基数": b, "费率": it["费率"], "金额": amt})
        return round(s, 2)

    cs = take("总价措施费")
    manage = take("企业管理费")
    profit = take("利润")
    gf = take("规费")
    pretax = round(other + cs + manage + profit + gf, 2)

    # 第二轮：以税前造价为基数的税金 / 附加税
    tax = 0.0
    for cat in ("税金", "附加税"):
        for it in r.get(cat, []):
            b = base_of(it["基数"])
            if b is not None:
                continue                     # 人工费基数的已在上一轮计入
            proj = it["项目"]
            if "一般计税" in proj and tax_mode != "一般计税":
                continue
            if "简易计税" in proj and tax_mode != "简易计税":
                continue
            if it.get("地区") and it["地区"] != region:
                continue
            rate = float(it["费率"])
            # 税率覆盖：营改增后增值税率多次下调（11%→10%→9%），实际工程常按现行税率计
            if tax_rate_override is not None and "增值税" in proj:
                rate = float(tax_rate_override)
            amt = round(pretax * rate / 100.0, 2)
            tax += amt
            steps.append({"类别": cat, "项目": proj, "基数名称": it["基数"],
                          "基数": pretax, "费率": rate, "金额": amt})
    tax = round(tax, 2)
    return {"状态": "OK", "口径": "2017", "专业": major, "计税": tax_mode,
            "定额人工费": round(labor, 2), "定额机械费": round(machinery, 2),
            "总价措施费": cs, "企业管理费": manage, "利润": profit, "规费": gf,
            "税前工程造价": pretax, "税金及附加": tax,
            "费用合计": round(pretax + tax, 2), "分项": steps}


def compute_2024(labor: float, *, tax_mode: str = "一般计税",
                 rates: dict | None = None) -> dict:
    """2024 口径取费（赣建城镇〔2025〕50号）。

    与 2017 的差异：
      1) 无独立规费（并入人工费调整，此处单列 0 并注明）；
      2) 总价措施拆四项：安全生产、文明施工、环境保护、临时设施；
      3) 一般计税：管理费费率 = 企业管理费 + 附加税；简易计税：管理费 × 1.0217；
      4) 增值税基数扣除专业工程暂估价。
    """
    d = rates or {"安全生产": 2.0, "文明施工": 1.0, "环境保护": 0.5, "临时设施": 1.2,
                  "企业管理费": 6.0, "附加税": 1.2, "利润": 4.0, "增值税": 9.0}
    cs = {k: round(labor * d[k] / 100.0, 2) for k in ("安全生产", "文明施工", "环境保护", "临时设施")}
    cs_total = round(sum(cs.values()), 2)
    if tax_mode == "一般计税":
        manage_rate = d["企业管理费"] + d["附加税"]
        manage = round(labor * manage_rate / 100.0, 2)
    else:
        manage_rate = round(d["企业管理费"] * 1.0217, 4)
        manage = round(labor * manage_rate / 100.0, 2)
    profit = round(labor * d["利润"] / 100.0, 2)
    pretax = round(cs_total + manage + profit, 2)
    tax = round(pretax * d["增值税"] / 100.0, 2)
    return {"状态": "OK", "口径": "2024", "计税": tax_mode, "定额人工费": round(labor, 2),
            "总价措施明细": cs, "总价措施费": cs_total,
            "企业管理费": manage, "管理费费率": manage_rate, "利润": profit,
            "规费": 0.0, "规费说明": "2024 口径无独立规费，并入人工费调整",
            "税前费用合计": pretax, "增值税": tax, "费用合计": round(pretax + tax, 2)}


def compute_multi(units: list, *, tax_mode: str = "一般计税", region: str = "在市区",
                  other: float = 0.0, tax_rate_override: float | None = None,
                  bill_includes_manage: bool = True,
                  measure_override: float | None = None) -> dict:
    """建设项目多专业取费：各单位工程按自己的专业费率计取，再汇总计税。

    units = [{"单位工程":"道路","专业":"市政建筑工程","人工费":x,"机械费":y,"其他项目":0}, …]
    单专业项目传一条即可（与 compute_2017 等价）。

    bill_includes_manage: 分部分项是否为「综合单价合价」（已含管理费+利润）。
      清单计价常规为 True —— 此时管理费/利润只作分析，不重复计入合计。
      定额计价为 False —— 需另加管理费/利润。
    """
    parts, tot = [], {"总价措施费": 0.0, "企业管理费": 0.0, "利润": 0.0, "规费": 0.0}
    for u in units:
        fe = compute_2017(float(u.get("人工费", 0)), u.get("专业", "建筑工程"),
                          tax_mode=tax_mode, machinery=float(u.get("机械费", 0)),
                          region=region, other=float(u.get("其他项目", 0)))
        if fe.get("状态") != "OK":
            parts.append({"单位工程": u.get("单位工程", ""), "专业": u.get("专业", ""),
                          "状态": "无费率"})
            continue
        bf = float(u.get("分部分项", 0) or 0)     # 该单位工程的分部分项合价
        extra = 0.0 if bill_includes_manage else (fe["企业管理费"] + fe["利润"])
        parts.append({"单位工程": u.get("单位工程", ""), "专业": u.get("专业", ""),
                      "分部分项": round(bf, 2),
                      "人工费": fe["定额人工费"], "机械费": fe["定额机械费"],
                      "总价措施费": fe["总价措施费"], "企业管理费": fe["企业管理费"],
                      "利润": fe["利润"], "规费": fe["规费"],
                      "税前工程造价": round(bf + fe["总价措施费"] + fe["规费"] + extra, 2),
                      "状态": "OK"})
        for k in tot:
            tot[k] += fe[k]
    pretax = round(sum(p.get("税前工程造价", 0) for p in parts) + float(other or 0), 2)
    if measure_override is not None:
        # 用源表实测措施费替换费率计算值（对账/审核场景）
        diff = float(measure_override) - round(tot["总价措施费"], 2)
        pretax = round(pretax + diff, 2)
        tot["总价措施费"] = float(measure_override)
    # 税金按汇总税前统一计（分专业税额一致，合并计税是常规做法）
    rate = float(tax_rate_override) if tax_rate_override is not None else (
        11.0 if tax_mode == "一般计税" else 3.0)
    tax = round(pretax * rate / 100.0, 2)
    if tax_mode == "简易计税":
        tax = round(tax + pretax * 0.36 / 100.0, 2)      # 附加税（市区）
    return {"状态": "OK", "口径": "2017-多专业", "计税": tax_mode,
            "分部分项含管理利润": bill_includes_manage,
            "单位工程数": len(units),
            "总价措施费": round(float(tot["总价措施费"]), 2),
            "措施费覆盖": measure_override,
            "企业管理费": round(tot["企业管理费"], 2),
            "利润": round(tot["利润"], 2), "规费": round(tot["规费"], 2),
            "其他项目": round(float(other or 0), 2),
            "税前工程造价": pretax, "税率": rate, "税金": tax,
            "费用合计": round(pretax + tax, 2), "分专业": parts}


def compare(labor: float, major: str = "建筑工程") -> dict:
    """同一人工费下 2017 与 2024 口径对比。"""
    a = compute_2017(labor, major)
    b = compute_2024(labor)
    return {"2017": a.get("费用合计"), "2024": b.get("费用合计"),
            "差额": round((b.get("费用合计") or 0) - (a.get("费用合计") or 0), 2)}


def verify() -> int:
    print("=== 费率表覆盖 ===")
    for m in MAJORS:
        r = load_rates(m)
        n = sum(len(v) for v in r.values())
        print("   %-46s %2d 类 %2d 项" % (m[:44], len(r), n))
    print("=== 2017 取费（建筑工程，人工费 100,000）===")
    a = compute_2017(100000, "建筑工程")
    for k in ("总价措施费", "企业管理费", "利润", "规费", "附加税", "税金",
              "税前费用合计", "费用合计"):
        print("   %-12s %12s" % (k, format(a.get(k, 0), ",.2f")))
    print("=== 2024 取费（同人工费）===")
    b = compute_2024(100000)
    for k in ("总价措施费", "企业管理费", "利润", "规费", "税前费用合计", "增值税", "费用合计"):
        print("   %-12s %12s" % (k, format(b.get(k, 0), ",.2f")))
    print("=== 两口径对比 ===")
    c = compare(100000)
    print("   2017 %s｜2024 %s｜差 %s" % (format(c["2017"], ",.2f"),
                                        format(c["2024"], ",.2f"), format(c["差额"], ",.2f")))
    return 0


if __name__ == "__main__":
    raise SystemExit(verify())
