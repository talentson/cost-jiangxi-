# -*- coding: utf-8 -*-
"""完整单位工程造价：分部分项（assemble）+ 措施一（脚手架/模板）+ 措施二（垂直运输等）+ 取费。

口径（江西 2017 费用定额）：
  税前造价 = 分部分项 + 单价措施 + 总价措施 + 其他项目 + 管理费 + 利润 + 规费
  总造价   = 税前造价 + 税金
"""
from __future__ import annotations

import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fname))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


asm = _load("asm", "assemble.py")
fee = _load("fee", "fee_engine.py")
ms1 = _load("ms1", "measure.py")
ms2 = _load("ms2", "measure2.py")
oit = _load("oit", "other_items.py")
calc = _load("calc", "20_calc.py")


def build(project: dict, rates: dict | None = None) -> dict:
    """project = {
         "清单": [{"名称","单位","工程量","定额","book","swaps"}],
         "结构类型","檐高","建筑面积","外墙周长","层高",
         "混凝土": [...], "大型机械": [...], "降水井点": n,
         "其他项目": [{"name","amount"}]
       }
       rates = {"管理费":8,"利润":5,"安全文明":..., "temp":..., "规费":..., "税金":9}
    """
    r = rates or {}
    lines, fbfx_total = [], 0.0
    for b in project.get("清单", []):
        res = asm.assemble(
            {"名称": b.get("名称", ""), "单位": b.get("单位", ""), "工程量": b.get("工程量", 0),
             "计税方式": b.get("计税方式") or r.get("计税", "一般计税"),
             "算价差": bool(b.get("算价差") if b.get("算价差") is not None
                            else project.get("算价差")),
             "价格期间": b.get("价格期间") or project.get("价格期间") or ""},
            b.get("定额", ""), book=b.get("book", "2017"), swaps=b.get("swaps"),
            rate_manage=float(r.get("管理费", 0)), rate_profit=float(r.get("利润", 0)))
        lines.append(res)
        if res.get("状态") == "OK":
            fbfx_total += float(res.get("合价") or 0)
    # 措施一
    m1 = ms1.build(project)
    m1_total = float(m1.get("合计(已计价)") or 0)
    # 措施二
    m2 = ms2.build(project)
    m2_total = float(m2.get("合计") or 0)
    # 取费：优先走费率表（基数感知），未给专业时退回按传入费率
    base = fbfx_total + m1_total + m2_total
    # 其他项目：支持分类结构（暂列/暂估/计日工/总包服务费），也兼容旧的 {name,amount}
    raw_other = project.get("其他项目", [])
    if raw_other and isinstance(raw_other[0], dict) and ("类别" in raw_other[0]
                                                          or "基数" in raw_other[0]):
        oi = oit.build(raw_other)
        other = oi["合计"]
        other_detail = oi
    else:
        other = sum(float(o.get("amount") or 0) for o in raw_other)
        other_detail = {"明细": [{"类别": "其他", "名称": o.get("name"), "金额": o.get("amount")}
                                 for o in raw_other], "合计": other,
                        "参与计税部分": other, "计税时扣除": 0.0}
    major = project.get("专业", "")
    if major and r.get("用费率表", True):
        # 定额人工费 / 机械费：从清单明细里取（assemble 已返回）
        # 计费基数 = 分部分项人工费 + 单价措施（措施一 + 措施二）人工费
        labor = sum(float(x.get("人工费") or 0) * float(x.get("定额量") or 0)
                    for x in lines if x.get("状态") == "OK")
        labor += float(m1.get("人工费合计") or 0) + float(m2.get("人工费合计") or 0)
        mach = sum(float(x.get("机械费") or 0) * float(x.get("定额量") or 0)
                   for x in lines if x.get("状态") == "OK")
        # 材料价差只计税金：并入 other（计税基数含它，但不进取费）
        _diff0 = round(sum(float(x.get("材料价差") or 0) for x in lines), 2)
        fe = fee.compute_2017(labor, major, tax_mode=r.get("计税", "一般计税"),
                              machinery=mach, other=base + other + _diff0,
                              tax_rate_override=r.get("税率"))
        # 专业工程暂估价在计税费率表路径下也要从计税基数扣除
        _ded = float((other_detail or {}).get("计税时扣除") or 0)
        if _ded:
            # 语义区分：税前工程造价保持全额，另设计税基数（扣除专业工程暂估价）
            fe["税前工程造价"] = round(fe.get("税前工程造价", 0), 2)
            _base2 = round(float(fe["税前工程造价"]) - _ded, 2)
            fe["计税基数"] = _base2
            fe["计税扣除"] = _ded
            _rate = float(fe.get("税率") or (9.0 if r.get("计税", "一般计税") == "一般计税" else 3.36))
            fe["税金及附加"] = round(_base2 * _rate / 100.0, 2)
            # 总造价 = 税前全额 + 税金（专业暂估价含在造价内，只是不进计税基数）
            fe["费用合计"] = round(float(fe["税前工程造价"]) + fe["税金及附加"], 2)
        manage = fe.get("企业管理费", 0.0)
        profit = fe.get("利润", 0.0)
        total_cs = fe.get("总价措施费", 0.0)
        gf = fe.get("规费", 0.0)
        pretax = fe.get("税前工程造价", 0.0)
        tax = fe.get("税金及附加", 0.0)
        total = fe.get("费用合计", 0.0)
        rate_src = "费率表(%s/%s)" % (major, fe.get("计税"))
    else:
        manage = round(base * float(r.get("管理费", 0)) / 100.0, 2)
        profit = round(base * float(r.get("利润", 0)) / 100.0, 2)
        total_cs = round(base * (float(r.get("安全文明", 0)) + float(r.get("临时设施", 0))
                                 + float(r.get("其他措施", 0))) / 100.0, 2)
        gf = round(base * float(r.get("规费", 0)) / 100.0, 2)
        _diff1 = round(sum(float(x.get("材料价差") or 0) for x in lines), 2)
        pretax = round(base + other + _diff1 + manage + profit + total_cs + gf, 2)
        # 计税基数扣除专业工程暂估价（GB 50500-2024 口径）
        deduct = float((other_detail or {}).get("计税时扣除") or 0)
        tax_base = round(pretax - deduct, 2)
        tax = round(tax_base * float(r.get("税金", 9)) / 100.0, 2)
        r["_计税基数"] = tax_base
        r["_计税扣除"] = deduct
        total = round(pretax + tax, 2)
        rate_src = "传入费率"
    # 下浮（中标下浮率）与让利（发包人要求的总额减让），两者可同时存在、留痕
    down = float(project.get("下浮率", 0) or 0)
    concession = float(project.get("让利金额", 0) or 0)
    concession_rate = float(project.get("让利率", 0) or 0)
    if concession_rate and not concession:
        concession = round(total * concession_rate / 100.0, 2)
    after_down = round(total * (1 - down / 100.0), 2)
    final_total = round(after_down - concession, 2)
    # 措施项目按「单价措施（可计量）/ 组织措施（总价措施）」两类归并
    unit_measures = round(float(fbfx_total), 2)  # 占位，下面覆盖
    diff_total = round(sum(float(x.get("材料价差") or 0) for x in lines), 2)
    return {
        "材料价差合计": diff_total,
        "下浮率%": down, "下浮后总造价": round(after_down, 2),
        "让利金额": round(concession, 2), "让利后总造价": final_total,
        "单价措施合计": round(float(m1_total) + float(m2_total), 2),
        "组织措施合计": round(float(total_cs), 2),
        "措施项目合计": round(float(m1_total) + float(m2_total) + float(total_cs), 2),
        "分部分项": round(fbfx_total, 2),
        "措施一(脚手架/模板)": round(m1_total, 2),
        "措施二(垂直运输等)": round(m2_total, 2),
        "其他项目": round(other, 2),
        "管理费": manage, "利润": profit, "总价措施": total_cs, "规费": gf,
        "税前造价": pretax, "税金": tax, "工程总造价": total,
        "其他项目明细": other_detail,
        "清单明细": lines, "措施一明细": m1, "措施二明细": m2,
        "费率": r, "取费来源": rate_src,
    }


def demo() -> int:
    project = {
        "结构类型": "框架结构", "檐高": 45, "建筑面积": 8000, "外墙周长": 260, "层高": 4.2,
        "清单": [
            {"名称": "现浇混凝土支撑梁", "单位": "m3", "工程量": 120, "定额": "3-3-23",
             "swaps": [{"规则": "混凝土换等级", "参数": "C30"}]},
        ],
        "混凝土": [{"构件": "梁", "体积": 120, "b": 0.3, "h": 0.6},
                   {"构件": "板", "体积": 300, "t": 0.12}],
        "大型机械": [{"机型": "自升式塔式起重机", "台次": 1},
                     {"机型": "施工电梯", "台次": 1}],
        "降水井点": 20,
    }
    rates = {"管理费": 8, "利润": 5, "安全文明": 3.5, "临时设施": 1.2, "其他措施": 1.0,
             "规费": 3.0, "税金": 9}
    r = build(project, rates)
    for k in ("分部分项", "措施一(脚手架/模板)", "措施二(垂直运输等)", "管理费", "利润",
              "总价措施", "规费", "税前造价", "税金", "工程总造价"):
        print("  %-22s %14s" % (k, format(r[k], ",.2f")))
    # 闭合校验
    s = (r["分部分项"] + r["措施一(脚手架/模板)"] + r["措施二(垂直运输等)"] + r["其他项目"]
         + r["管理费"] + r["利润"] + r["总价措施"] + r["规费"] + r["税金"])
    print("  闭合校验 %.2f vs %.2f → 差 %.2f" % (s, r["工程总造价"], s - r["工程总造价"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(demo())
