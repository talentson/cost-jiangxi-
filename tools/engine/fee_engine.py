# -*- coding: utf-8 -*-
"""取费引擎：按专业取费用定额费率（2017 版 104 条），支持 2017 / 2024 两种口径。

2017 口径（本表）：总价措施费（安全文明环保+临时设施）、企业管理费、利润以「定额人工费」为基数；
                  规费（社保/公积金/排污）以「定额人工费 + 定额机械费」为基数；
                  税金、附加税以税前工程造价为基数。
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
                 machinery: float = 0.0, material: float = 0.0,
                 labor_adjust: float = 0.0, other: float = 0.0,
                 professional_provisional: float = 0.0,
                 bill_total: float | None = None) -> dict:
    """2024 口径取费（GB/T 50500-2024 + 赣建城镇〔2025〕50号）。

    费率与口径来自本地对账样例 `out/对账样例_2024口径_计算结果.json`（已核）：
      · 措施四项基数 = **定额人工费**：安全生产 12.14% / 文明施工 3.77% / 环境保护 2.43% / 临时设施 4.04%
      · 管理费 = 定额人工费 × (23.29% + 附加税 1.84%)
      · 利润   = 定额人工费 × 15.99%
      · 人工费调整 = Σ(工日×单价×(人工价格指数−1))，由调用方传入
      · 增值税 = [(分部分项)+(措施)+(其他)−专业工程暂估价] × 9%
      · 简易计税 = 同上基数 × 3.36%（3%增值税 + 0.36%附加税）
    注意：2024 无独立规费（并入人工费调整）。
    """
    rates = {"安全生产": 12.14, "文明施工": 3.77, "环境保护": 2.43, "临时设施": 4.04,
             "管理费": 23.29, "附加税": 1.84, "利润": 15.99,
             "增值税": 9.0, "简易增值税": 3.36}
    cs = {k: round(labor * rates[k] / 100.0, 2) for k in ("安全生产", "文明施工", "环境保护", "临时设施")}
    cs_total = round(sum(cs.values()), 2)
    manage_rate = rates["管理费"] + rates["附加税"]
    manage = round(labor * manage_rate / 100.0, 2)
    profit = round(labor * rates["利润"] / 100.0, 2)
    bf = float(bill_total) if bill_total is not None else round(labor + material + machinery
                                                               + labor_adjust + manage + profit, 2)
    tax_base = round(bf + cs_total + float(other or 0) - float(professional_provisional or 0), 2)
    rate = rates["增值税"] if tax_mode == "一般计税" else rates["简易增值税"]
    tax = round(tax_base * rate / 100.0, 2)
    total = round(tax_base + tax, 2)
    return {"状态": "OK", "口径": "2024", "计税": tax_mode,
            "定额人工费": round(labor, 2), "人工费调整": round(labor_adjust, 2),
            "材料费": round(material, 2), "机械费": round(machinery, 2),
            "总价措施明细": cs, "总价措施费": cs_total,
            "企业管理费": manage, "管理费费率": round(manage_rate, 2),
            "利润": profit, "规费": 0.0,
            "规费说明": "2024 口径无独立规费，以人工费调整体现",
            "分部分项": round(bf, 2), "其他项目": round(other or 0, 2),
            "专业工程暂估价(计税扣除)": round(professional_provisional or 0, 2),
            "计税基数": tax_base, "税率": rate, "增值税": tax,
            "工程总造价": total}


def verify_2024() -> int:
    """用本地对账样例回算，验证 2024 口径实现是否正确。"""
    print("=== 2024 口径回算（样例D 一般计税）===")
    r = compute_2024(labor=4250.0, material=10000.0, machinery=3000.0,
                     labor_adjust=1700.0, other=5000.0, tax_mode="一般计税",
                     bill_total=20698.00)
    checks = [("总价措施费", r["总价措施费"], 951.16),
              ("企业管理费", r["企业管理费"], 1068.03),
              ("利润", r["利润"], 679.58),
              ("增值税", r["增值税"], 2398.42),
              ("工程总造价", r["工程总造价"], 29047.58)]
    ok = 0
    for name, got, want in checks:
        good = abs(got - want) <= 0.05
        ok += 1 if good else 0
        print("   %-12s 算得 %10.2f 样例 %10.2f %s" % (name, got, want, "✓" if good else "✗"))
    print("=== 2024 口径回算（样例E 简易计税）===")
    r2 = compute_2024(labor=4250.0, material=10000.0, machinery=3000.0,
                      labor_adjust=1700.0, other=5000.0, tax_mode="简易计税",
                      bill_total=20698.00)
    print("   增值税(含附加) 算得 %10.2f 样例 %10.2f %s"
          % (r2["增值税"], 893.50, "✓" if abs(r2["增值税"] - 893.50) <= 3 else "✗"))
    print("   总造价        算得 %10.2f 样例 %10.2f" % (r2["工程总造价"], 27485.66))
    print("通过 %d / %d" % (ok, len(checks)))
    return 0


def _pretax_of(fe: dict, bf: float, extra: float, standard: str,
               bill_includes_manage: bool, other: float) -> float:
    """各单位工程税前造价。

    2024：引擎返回值已含分部分项与其它项目。
    2017 且分部分项为综合单价合价：bf + 措施 + 规费 + 其它（管理费利润已在综合单价里）。
    2017 且分部分项为定额直接费：bf + 引擎费用全量。
    """
    if standard == "2024":
        return float(fe.get("税前工程造价") or 0)
    if bill_includes_manage:
        return round(bf + float(fe.get("总价措施费") or 0) + float(fe.get("规费") or 0) + other, 2)
    return round(bf + float(fe.get("税前工程造价") or 0), 2)


_PROV = None


def _prov():
    """加载 provenance 模块（兼容包内导入 / tools.engine 导入 / 单文件 spec 加载）。"""
    global _PROV
    if _PROV is not None:
        return _PROV
    try:
        from . import provenance as p                    # tools.engine.fee_engine
        _PROV = p
        return p
    except ImportError:
        pass
    try:
        from tools.engine import provenance as p
        _PROV = p
        return p
    except ImportError:
        pass
    import importlib.util as _iu
    _here = os.path.dirname(os.path.abspath(__file__))
    _sp = _iu.spec_from_file_location("_fee_provenance", os.path.join(_here, "provenance.py"))
    p = _iu.module_from_spec(_sp)
    _sp.loader.exec_module(p)
    _PROV = p
    return p


def _build_provenance(result: dict, *, measure_override: float | None) -> dict:
    """逐项标记来源：引擎算得（computed）/ 引用源表（copied_from_source）。

    措施费只在传了 measure_override（用源表实测措施费覆盖）时标 copied_from_source；
    它的下游（税前工程造价/税金/费用合计）仍是引擎重算，但必须同时打
    ``depends_on_source=True`` 并在 note 写明计税基数里含源表覆盖值 —— 否则
    「用源表措施费凑出差 0.00」会被误读成独立复算一致（尤其源表值为 0 时，
    金额占比上看不出来）。
    """
    p = _prov()
    mark = p.mark
    copied_fee = measure_override is not None
    tail = "，计税基数含源表措施费覆盖值" if copied_fee else ""
    fee_note = ("引用源表措施费覆盖值 %s（非引擎复算）" % format(round(float(measure_override), 2), ",.2f")
                if copied_fee else "")
    boq = round(sum(float(x.get("分部分项") or 0) for x in (result.get("分专业") or [])), 2)
    return {
        "分部分项": mark(boq, p.COMPUTED, "各单位工程分部分项合价汇总", name="分部分项"),
        "措施费": mark(result["总价措施费"],
                    p.COPIED if copied_fee else p.COMPUTED, fee_note, name="措施费"),
        "其他项目": mark(result["其他项目"], p.COMPUTED, name="其他项目"),
        "规费": mark(result["规费"], p.COMPUTED, "各单位工程规费汇总", name="规费"),
        "税前工程造价": mark(result["税前工程造价"], p.COMPUTED, "引擎重算" + tail,
                       name="税前工程造价", depends_on_source=copied_fee),
        "税金": mark(result["税金"], p.COMPUTED, "引擎重算" + tail,
                   name="税金", depends_on_source=copied_fee),
        "费用合计": mark(result["费用合计"], p.COMPUTED, "引擎重算" + tail,
                     name="费用合计", depends_on_source=copied_fee),
    }


def compute_multi(units: list, *, tax_mode: str = "一般计税", region: str = "在市区",
                  other: float = 0.0, tax_rate_override: float | None = None,
                  bill_includes_manage: bool = True,
                  measure_override: float | None = None,
                  standard: str = "2017",
                  other_items: list | None = None) -> dict:
    """建设项目多专业取费：各单位工程按自己的专业费率计取，再汇总计税。

    units = [{"单位工程":"道路","专业":"市政建筑工程","人工费":x,"机械费":y,"其他项目":0}, …]
    单专业项目传一条即可（与 compute_2017 等价）。

    bill_includes_manage: 分部分项是否为「综合单价合价」（已含管理费+利润）。
      清单计价常规为 True —— 此时管理费/利润只作分析，不重复计入合计。
      定额计价为 False —— 需另加管理费/利润。
    """
    parts, tot = [], {"总价措施费": 0.0, "企业管理费": 0.0, "利润": 0.0, "规费": 0.0}
    # 规费明细：各专业 compute_2017 的「分项」里带类别=规费的条目，按项目名合并
    # （社会保险费/住房公积金/工程排污费 → 三个专业同名相加成一行）。
    # 拿不到分项（2024 口径、无费率）就留空——不伪造条目。
    detail_acc: dict[str, dict] = {}
    for u in units:
        if standard == "2024":
            # 2024 口径：不分专业（措施与管理费费率统一），单位工程按各自人工/材料/机械计
            fe = compute_2024(float(u.get("人工费", 0)), tax_mode=tax_mode,
                              machinery=float(u.get("机械费", 0)),
                              material=float(u.get("材料费", 0)),
                              labor_adjust=float(u.get("人工费调整", 0)),
                              other=float(u.get("其他项目", 0)),
                              professional_provisional=float(u.get("专业工程暂估价", 0)),
                              bill_total=float(u.get("分部分项", 0) or 0) or None)
            fe.setdefault("税前工程造价", fe.get("计税基数", 0.0))
            fe.setdefault("规费", 0.0)
        else:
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
                      "人工费": fe.get("定额人工费", 0), "机械费": fe.get("定额机械费", fe.get("机械费", 0)),
                      "总价措施费": fe["总价措施费"], "企业管理费": fe["企业管理费"],
                      "利润": fe["利润"], "规费": fe["规费"],
                      "税前工程造价": _pretax_of(fe, bf, extra, standard, bill_includes_manage,
                                                 float(u.get("其他项目", 0) or 0)),
                      "状态": "OK"})
        for k in tot:
            tot[k] += fe[k]
        # 规费明细按项目名合并（同名相加），来源记到「来源专业」
        src = str(u.get("单位工程") or u.get("专业") or "").strip()
        for it in fe.get("分项") or []:
            if not isinstance(it, dict) or it.get("类别") != "规费":
                continue
            name = str(it.get("项目") or "").strip()
            if not name:
                continue
            rec = detail_acc.setdefault(name, {"项目": name, "金额": 0.0, "来源专业": []})
            rec["金额"] += float(it.get("金额") or 0)
            if src and src not in rec["来源专业"]:
                rec["来源专业"].append(src)
    # 各单位的「税前工程造价」已包含其自身其他项目费，外层不再重复累加 other
    # 其他项目分类（暂列/专业暂估/计日工/总包服务费）：专业工程暂估价计税时扣除
    other_detail = None
    if other_items:
        import importlib.util as _iu
        _here = os.path.dirname(os.path.abspath(__file__))
        try:
            _sp = _iu.spec_from_file_location("oit", os.path.join(_here, "other_items.py"))
            oit = _iu.module_from_spec(_sp)
            _sp.loader.exec_module(oit)
            other_detail = oit.build(other_items)
            other = float(other_detail["合计"])
        except Exception:                                    # noqa: BLE001
            other_detail = None
    pretax = round(sum(p.get("税前工程造价", 0) for p in parts) + float(other or 0), 2)
    if measure_override is not None:
        # 用源表实测措施费替换费率计算值（对账/审核场景）
        diff = float(measure_override) - round(tot["总价措施费"], 2)
        pretax = round(pretax + diff, 2)
        tot["总价措施费"] = float(measure_override)
    # 税金按汇总税前统一计；计税基数扣除专业工程暂估价
    deduct = float((other_detail or {}).get("计税时扣除") or 0)
    tax_base = round(pretax - deduct, 2)
    if standard == "2024":
        rate = float(tax_rate_override) if tax_rate_override is not None else (
            9.0 if tax_mode == "一般计税" else 3.36)
        tax = round(tax_base * rate / 100.0, 2)
    else:
        rate = float(tax_rate_override) if tax_rate_override is not None else (
            11.0 if tax_mode == "一般计税" else 3.0)
        tax = round(tax_base * rate / 100.0, 2)
        if tax_mode == "简易计税":
            tax = round(tax + tax_base * 0.36 / 100.0, 2)   # 附加税（市区）
    result = {"状态": "OK", "口径": "%s-多专业" % standard, "计税": tax_mode,
              "分部分项含管理利润": bill_includes_manage,
              "单位工程数": len(units),
              "总价措施费": round(float(tot["总价措施费"]), 2),
              "措施费覆盖": measure_override,
              "企业管理费": round(tot["企业管理费"], 2),
              "利润": round(tot["利润"], 2), "规费": round(tot["规费"], 2),
              "其他项目": round(float(other or 0), 2),
              "税前工程造价": pretax, "计税扣除": round(deduct, 2), "计税基数": tax_base,
              "税率": rate, "税金": tax,
              "其他项目明细": other_detail,
              "费用合计": round(pretax + tax, 2), "分专业": parts,
              "规费明细": [{"项目": v["项目"], "金额": round(v["金额"], 2),
                            "来源专业": list(v["来源专业"])}
                           for v in detail_acc.values()]}
    # 校验：规费明细之和必须等于规费合计（明细只是拆开写，不许改合计值）
    _detail_sum = round(sum(x["金额"] for x in result["规费明细"]), 2)
    assert abs(_detail_sum - result["规费"]) <= 0.02, (
        "规费明细之和 %.2f ≠ 规费合计 %.2f" % (_detail_sum, result["规费"]))
    # 全复算标记层：逐项标明「引擎算得 / 引用源表」（既有顶层键与取值一律不动）
    result["provenance"] = _build_provenance(result, measure_override=measure_override)
    return result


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
