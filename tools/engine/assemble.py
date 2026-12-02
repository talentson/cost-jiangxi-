# -*- coding: utf-8 -*-
"""组价装配：清单项 + 定额 + 换算选项 → 综合单价（统一入口）。

流程：
  1. 清单量 → 定额量（单位系数换算，convert.to_quota_qty）
  2. 装载消耗量（quota2017_calc.load_norm）
  3. 依次应用换算（swap / formwork）
  4. 算三费与综合单价
  5. 返回每一步的可读说明（供报表引用依据）
"""
from __future__ import annotations

import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name: str, fname: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fname))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


q17 = _load("q17", "quota2017_calc.py")
cv = _load("cv", "convert.py")
sw = _load("sw", "swap.py")
fw = _load("fw", "formwork.py")


def assemble(bill: dict, quota_code: str, *, book: str = "2017",
             swaps: list | None = None, rate_manage: float = 0.0,
             rate_profit: float = 0.0) -> dict:
    """清单项组价。bill={"名称","单位","工程量"}；swaps=[{"规则":"混凝土换等级","参数":"C30"},…]"""
    steps = []
    if not (quota_code or "").strip():
        return {"状态": "无定额编号", "说明": "定额编号为空", "步骤": steps}
    # 计算式优先：给了清单式计算式则以它求值，并留痕
    expr = bill.get("清单式计算式") or bill.get("计算式")
    if expr:
        qe = _load("qe", "quantity_expr.py")
        ev = qe.evaluate(str(expr))
        if ev["结果"] is None:
            return {"状态": "计算式无效", "说明": ev["状态"], "步骤": steps}
        bill = dict(bill)
        bill["工程量"] = ev["结果"]
        steps.append({"step": "清单量计算式", "detail": "%s = %g%s"
                      % (ev["计算式"], ev["结果"], (" #" + ev["备注"]) if ev["备注"] else "")})
    # 清单单位与定额单位不同（如清单 m3/根、定额 m3）→ 用用户给的换算系数
    bu, qu0 = bill.get("单位", ""), ""
    factor = bill.get("清单单位换算系数")
    if bu and "/" in str(bu) and factor:
        bill = dict(bill)
        # 「m3/根」是二选一单位：斜杠前是口径基准（m3），后是可选计数单位（根）
        base = str(bu).split("/")[0].strip()
        bill["单位"] = base
        bill["工程量"] = float(bill.get("工程量", 0) or 0) * float(factor)
        steps.append({"step": "清单单位换算", "detail": "%s → %s：%g × %g（每根体积）= %g %s"
                      % (bu, base, float(bill.get("工程量", 0) or 0) / (float(factor) or 1),
                         float(factor), float(bill.get("工程量", 0) or 0), base)})
    # 定额量计算式（给了就直接用，不再走单位换算）
    if bill.get("定额式计算式"):
        qe = _load("qe", "quantity_expr.py")
        ev2 = qe.evaluate(str(bill["定额式计算式"]))
        if ev2["结果"] is None:
            return {"状态": "定额计算式无效", "说明": ev2["状态"], "步骤": steps}
        bill = dict(bill)
        bill["工程量"] = ev2["结果"]
        bill["已是定额量"] = True
        steps.append({"step": "定额量计算式", "detail": "%s = %g"
                      % (ev2["计算式"], ev2["结果"])})
    # 1) 单位换算（若调用方已给出定额量，则跳过换算，避免重复除以系数）
    if bill.get("已是定额量"):
        conv = {"定额量": float(bill.get("工程量", 0) or 0),
                "说明": "已是定额量，跳过单位换算"}
    else:
        qunit = cv.quota_unit_of(quota_code, book=book)
        conv = cv.to_quota_qty(bill.get("工程量", 0), bill.get("单位", ""), qunit)
    if conv["定额量"] is None:
        return {"状态": "无法换算", "说明": conv["说明"], "步骤": steps}
    # 单位不一致且未声明「已是定额量」→ 拒绝换算，避免把 t 当 m3 直接相乘
    if (not bill.get("已是定额量")) and str(conv.get("说明", "")).startswith("单位不同"):
        return {"状态": "单位不符", "说明": conv["说明"], "步骤": steps}
    steps.append({"step": "单位换算", "detail": conv["说明"], "定额量": conv["定额量"]})

    # 2) 装载消耗量
    item = q17.load_norm_any(quota_code, qty=conv["定额量"], book=book)
    if not item:
        return {"状态": "无消耗量", "说明": "子目 %s 在 %s 库中无消耗量" % (quota_code, book),
                "步骤": steps}
    # 计税口径影响材料价：一般计税用除税价，简易计税用含税价
    tax_mode = str(bill.get("计税方式") or "一般计税")
    if tax_mode == "简易计税":
        mt = _load("mt", "material_tax.py")
        n = 0
        rates_tbl = mt.rates_of(str(bill.get("价格期间") or ""))
        for c in item.consumptions:
            if c.kind != "材料":
                continue
            # 按材料类别取平均税率（赣建价〔2019〕1号：砂石/砼 3.01%、一般 12.75%…）
            if "混凝土" in c.name or "砼" in c.name:
                rate = rates_tbl["商品混凝土"]
            elif any(k in c.name for k in ("砂", "碎石", "石屑", "土", "粘土")):
                rate = rates_tbl["砂土石"]
            elif any(k in c.name for k in ("苗木", "原木", "农产品")):
                rate = rates_tbl["苗木农产品"]
            else:
                rate = rates_tbl["一般材料"]
            newp = mt.in_tax(c.price, rate)     # 定额价为不含税时，简易计税需换回含税
            if abs(newp - c.price) > 1e-9:
                c.price = newp
                n += 1
        if n:
            steps.append({"step": "材料含税化", "detail": "简易计税：%d 种材料价按含税口径" % n})
    base0 = item.cost()
    steps.append({"step": "装载定额", "detail": "%s %s（%s）"
                  % (item.code, item.name, item.unit), "基价": base0["定额基价"]})

    # 3) 换算
    applied = []
    for s in (swaps or []):
        rule = s.get("规则", "")
        try:
            if rule == "混凝土换等级":
                r = sw.concrete_grade(item, s["参数"])
            elif rule == "砂浆换标号":
                r = sw.mortar_grade(item, s["参数"])
            elif rule == "预拌改现拌":
                r = sw.to_site_mixed(item)
            elif rule == "草袋改薄膜":
                r = sw.curing_swap(item, to_film=True)
            elif rule == "按配合比换标号":
                r = sw.concrete_grade_by_mix(item, s["参数"])
            elif rule == "材料换价":
                ov = s.get("参数") or {}
                n = 0
                for c in item.consumptions:
                    if c.kind == "材料" and c.name in ov:
                        c.price = float(ov[c.name])
                        n += 1
                r = {"规则": "材料换价", "替换": [{"数量": n}], "缺失": []}
            else:
                applied.append({"规则": rule, "结果": "未实现"})
                continue
            applied.append({"规则": rule, "参数": s.get("参数", ""),
                            "替换数": len(r.get("替换", [])),
                            "缺失": r.get("缺失", [])})
        except Exception as e:                      # noqa: BLE001
            applied.append({"规则": rule, "结果": "异常：%s" % e})
    steps.append({"step": "换算", "detail": applied})

    # 3.5) 材料价差（可选）：按价差表口径单独列示，不进综合单价
    diff_rows, diff_total = [], 0.0
    if bill.get("算价差"):
        try:
            pdt = _load("pdt", "price_diff_table.py")
            r = pdt.build_diff([quota_code], {quota_code: conv["定额量"]}, book=book or "2017")
            diff_rows = [x for x in r["明细"] if x.get("价差金额") is not None]
            diff_total = r["价差合计"]
            steps.append({"step": "材料价差", "detail": "可调 %d 行，价差合计 %.2f（只计税金）"
                          % (len(diff_rows), diff_total)})
        except Exception as e:                               # noqa: BLE001
            steps.append({"step": "材料价差", "detail": "计算失败：%s" % e})

    # 4) 算价
    c = item.cost()
    total_quota = item.total                      # 定额量 × 基价
    manage = round(float(total_quota) * rate_manage / 100.0, 2)
    profit = round(float(total_quota) * rate_profit / 100.0, 2)
    bill_qty = max(float(bill.get("工程量", 0) or 0), 1e-9)
    unit_price = round((float(total_quota) + manage + profit) / bill_qty, 2)
    # 双口径单价：清单自然单位 vs 定额扩大单位
    quota_qty = float(conv["定额量"] or 0)
    price_per_quota_unit = round(float(total_quota) / quota_qty, 2) if quota_qty else None
    from_unit = cv.unit_factor(item.unit or "")
    per_natural = round(price_per_quota_unit / from_unit[0], 2) if price_per_quota_unit else None
    steps.append({"step": "计价", "detail": "合价 %.2f + 管理费 %.2f + 利润 %.2f" %
                  (total_quota, manage, profit), "综合单价": unit_price})

    warn = q17.code_warnings(quota_code)
    return {"状态": "OK", "清单": bill.get("名称", ""), "定额编号": quota_code,
            "风险提示": warn,
            "定额量": conv["定额量"], "基价": c["定额基价"],
            "人工费": c["人工费"], "材料费": c["材料费"], "机械费": c["机械费"],
            "合价": round(float(total_quota), 2), "管理费": manage, "利润": profit,
            "综合单价": unit_price, "换算": applied, "步骤": steps,
            "材料价差": round(diff_total, 2), "价差明细": diff_rows,
            "定额单位": item.unit, "定额单位系数": from_unit[0],
            "每定额单位基价": price_per_quota_unit,
            "每自然单位基价": per_natural,
            "自然单位": from_unit[1]}


def assemble_multi(bill: dict, quotas: list, *, rate_manage: float = 0.0,
                   rate_profit: float = 0.0) -> dict:
    """一条清单挂多条定额（如 梁 = 混凝土 + 模板 + 钢筋）。

    quotas = [{"定额":"3-3-23","book":"2017","系数":1.0,"swaps":[…],"角色":"混凝土"}, …]
    「系数」用于同一清单量在不同定额间的换算比例（模板按接触面积时可用几何算出后传入绝对量）。
    """
    parts, steps = [], []
    total = 0.0
    for q in quotas:
        code = q.get("定额") or q.get("编号") or ""
        qty = float(bill.get("工程量", 0)) * float(q.get("系数", 1.0))
        sub = assemble({"名称": bill.get("名称", ""), "单位": bill.get("单位", ""),
                        "工程量": qty, "已是定额量": bool(q.get("已是定额量")),
                        "算价差": bool(bill.get("算价差"))},
                       code, book=q.get("book", "2017"), swaps=q.get("swaps"),
                       rate_manage=0.0, rate_profit=0.0)
        sub["角色"] = q.get("角色", "")
        parts.append(sub)
        if sub.get("状态") == "OK":
            total += float(sub.get("合价") or 0)
        steps.append({"角色": q.get("角色", ""), "定额": code,
                      "状态": sub.get("状态"), "合价": sub.get("合价")})
    manage = round(total * rate_manage / 100.0, 2)
    profit = round(total * rate_profit / 100.0, 2)
    qty = float(bill.get("工程量", 0) or 1e-9)
    diff_total = round(sum(float(p.get("材料价差") or 0) for p in parts), 2)
    diff_rows = [x for p in parts for x in (p.get("价差明细") or [])]
    return {"状态": "OK" if any(p.get("状态") == "OK" for p in parts) else "全部失败",
            "清单": bill.get("名称", ""), "工程量": bill.get("工程量", 0),
            "定额条数": len(quotas), "定额合价": round(total, 2),
            "材料价差": diff_total, "价差明细": diff_rows,
            "管理费": manage, "利润": profit,
            "综合单价": round((total + manage + profit) / qty, 2),
            "分项": parts, "步骤": steps}


def demo() -> int:
    bill = {"名称": "现浇混凝土矩形梁", "单位": "m3", "工程量": 12.5}
    r = assemble(bill, "3-3-23", book="2017",
                 swaps=[{"规则": "混凝土换等级", "参数": "C30"}],
                 rate_manage=8.0, rate_profit=5.0)
    for k in ("状态", "定额编号", "定额量", "基价", "合价", "综合单价"):
        print("  %-8s %s" % (k, r.get(k)))
    for s in r.get("步骤", []):
        print("   - %-8s %s" % (s["step"], str(s["detail"])[:90]))
    return 0


if __name__ == "__main__":
    raise SystemExit(demo())
