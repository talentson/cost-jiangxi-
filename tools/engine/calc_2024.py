# -*- coding: utf-8 -*-
"""2024 清单口径（GB/T 50500-2024 + 赣建城镇〔2025〕50号）计算 PoC。

依据：standards\\chm_qd\\
  附件1 建筑安装工程费用组成      —— 费用由「分部分项+措施+其他+增值税」组成，**无独立规费**
  附件2 建筑安装工程费用标准      —— 人工单价/人工价格指数、管理费+附加税+利润、措施费、增值税
  附件3 建筑安装工程费用计算程序表 —— (一)综合单价 6 步、(二)工程费用 5 步，各有一般/简易计税两套
  附件4 适用范围                  —— 专业划分与大型土石方界限（挖或填 4000m³）
  赣建城镇〔2025〕50号            —— **2026-03-01 起实施**，同时废止 2017 版费用定额等 5 件

程序与费率都是数据表（PROGRAMS / RATES），改数据不改代码。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\engine\\calc_2024.py
"""

import json
import os
import sys
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
OUT_JSON = os.path.join(WS, "out", "对账样例_2024口径_计算结果.json")
Q = Decimal("0.01")


def D(x):
    return Decimal(str(x))


def money(x):
    return D(x).quantize(Q, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------- 附件2 费率（原文值）
# 人工单价与人工价格指数（2026-03-01 起）
LABOR = {
    "建筑工程": ("85", "1.40"),
    "装饰工程": ("96", "1.38"),
    "通用安装工程": ("85", "1.35"),
    "市政建筑工程": ("85", "1.44"),
    "市政安装工程": ("85", "1.44"),
    "金属结构制作安装工程": ("85", "1.40"),
    "桩基工程": ("85", "1.40"),
    "园林绿化工程": ("100", "1.18"),
    "仿古建筑工程": ("117", "1.15"),
    "建筑工程大型土石方工程": ("85", "1.40"),
    "市政工程大型土石方工程": ("85", "1.40"),
}

# 管理费、附加税(市区/县城镇/不在)、利润；人工费 或 人工费+机械费 两种基数
FEE_STD = {
    "建筑工程": ("人工费", "23.29", ("1.84", "1.53", "0.92"), "15.99"),
    "装饰工程": ("人工费", "10.05", ("0.83", "0.69", "0.42"), "7.41"),
    "通用安装工程": ("人工费", "13.12", ("1.85", "1.54", "0.93"), "11.13"),
    "市政建筑工程": ("人工费", "25.35", ("2.84", "2.36", "1.42"), "23.81"),
    "市政安装工程": ("人工费", "19.77", ("2.18", "1.81", "1.09"), "16.01"),
    "金属结构制作安装工程": ("人工费", "14.08", ("1.11", "0.92", "0.56"), "13.95"),
    "桩基工程": ("人工费", "18.29", ("1.43", "1.19", "0.72"), "18.35"),
    "园林绿化工程": ("人工费", "14.88", ("1.86", "1.55", "0.93"), "12.75"),
    "仿古建筑工程": ("人工费", "27.01", ("1.94", "1.61", "0.97"), "19.52"),
    "建筑工程大型土石方工程": ("人工费+机械费", "11.61", ("0.92", "0.76", "0.46"), "7.98"),
    "市政工程大型土石方工程": ("人工费+机械费", "7.61", ("0.85", "0.71", "0.43"), "7.15"),
}

# 措施项目费（安全生产/文明施工/环境保护/临时设施），基数同 FEE_STD
MEASURE_STD = {
    "建筑工程": ("12.14", "3.77", "2.43", "4.04"),
    "装饰工程": ("5.78", "1.65", "0.83", "3.54"),
    "通用安装工程": ("6.04", "1.72", "0.86", "3.69"),
    "市政建筑工程": ("4.89", "1.65", "1.30", "2.89"),
    "市政安装工程": ("3.05", "0.87", "0.44", "1.87"),
    "金属结构制作安装工程": ("3.66", "1.04", "0.52", "2.24"),
    "桩基工程": ("4.16", "1.19", "0.59", "2.54"),
    "园林绿化工程": ("2.64", "0.81", "0.52", "1.59"),
    "仿古建筑工程": ("4.17", "1.27", "0.79", "12.16"),
    "建筑工程大型土石方工程": ("3.29", "0.94", "0.47", "2.00"),
    "市政工程大型土石方工程": ("1.42", "0.40", "0.20", "0.87"),
}

# 增值税
VAT = {"一般计税": ["9"], "简易计税": {"市区": "3.36", "县城镇": "3.30", "不在市区县城镇": "3.18"}}
SIMPLIFIED_MANAGE_FACTOR = "1.0217"   # 简易计税：管理费 = 基数×费率×1.0217（附件3 注）


def unit_price(item, specialty, tax_method, location="市区", show=True):
    """附件3（一）分部分项工程项目清单综合单价计算程序。"""
    base_kind, manage_rate, add_tax, profit_rate = FEE_STD[specialty]
    unit, index = LABOR[specialty]
    rate_name = {"市区": 0, "县城镇": 1, "不在市区县城镇": 2}[location]

    gd, price = D(item["工日"]), D(unit)
    p11 = money(gd * price)                       # (1.1) 人工费
    p12 = money(gd * price * (D(index) - 1))      # (1.2) 人工费调整
    p1 = money(p11 + p12)                         # 1 人工费
    p2 = money(item["材料费"])                     # 2 材料费
    p3 = money(item["机械费"])                     # 3 施工机具使用费
    p31 = p3                                      # (3.1) 机械费（本样例全部为机械）
    base = p11 if base_kind == "人工费" else money(p11 + p31)

    if tax_method == "一般计税":
        # 一般计税：管理费含附加税，费率 = 管理费费率 + 附加税费率
        rate = D(manage_rate) + D(add_tax[rate_name])
        p4 = money(base * rate / 100)
        note4 = "(%s)×(管理费%s%%+附加税%s%%)" % (
            "1.1" if base_kind == "人工费" else "1.1+3.1", manage_rate, add_tax[rate_name])
    else:
        # 简易计税：管理费 = 基数×管理费费率×1.0217；附加税并入增值税
        p4 = money(base * D(manage_rate) / 100 * D(SIMPLIFIED_MANAGE_FACTOR))
        note4 = "(%s)×%s%%×%s" % ("1.1" if base_kind == "人工费" else "1.1+3.1",
                                  manage_rate, SIMPLIFIED_MANAGE_FACTOR)
    p5 = money(base * D(profit_rate) / 100)       # 5 利润
    total = money(p1 + p2 + p3 + p4 + p5)         # 6 综合单价（金额）
    up = money(total / D(item["工程量"]))          # 单价 2 位
    amt = money(up * D(item["工程量"]))            # 合价 = 工程量×综合单价

    rows = [
        ("1.1", "人工费", "∑(工日消耗量×人工单价) = %s×%s" % (gd, price), str(p11)),
        ("1.2", "人工费调整", "∑(工日×单价×(人工价格指数-1)) = %s×%s×(%s-1)"
         % (gd, price, index), str(p12)),
        ("1", "人工费", "(1.1)+(1.2)", str(p1)),
        ("2", "材料费", "∑(材料消耗量×材料单价)", str(p2)),
        ("3", "施工机具使用费", "∑(台班消耗量×台班单价)", str(p3)),
        ("3.1", "其中：机械费", "∑(机械台班消耗量×台班单价)", str(p31)),
        ("4", "管理费", note4, str(p4)),
        ("5", "利润", "(%s)×%s%%" % ("1.1" if base_kind == "人工费" else "1.1+3.1",
                                     profit_rate), str(p5)),
        ("6", "综合单价", "1+2+3+4+5 = %s ÷ %s" % (total, item["工程量"]), str(up)),
    ]
    if show:
        print("\n[附件3 (一) 综合单价] 工程量=%s %s，%s，%s，%s"
              % (item["工程量"], item["计量单位"], specialty, tax_method, location))
        for seq, name, formula, val in rows:
            print("  %-5s %-12s %-62s %14s" % (seq, name, formula, val))
        print("  → 综合单价=%s 合价=%s" % (up, amt))
    return {"rows": rows, "unit_price": up, "amount": amt,
            "p11": p11, "p12": p12, "p1": p1, "p2": p2, "p3": p3, "p31": p31,
            "p4": p4, "p5": p5, "total": total}


def project_cost(unit_res, specialty, tax_method, location="市区",
                 other=None, show=True):
    """附件3（二）工程费用计算程序。other = {"暂列金额":x,"专业工程暂估价":y,...}"""
    other = other or {}
    m = MEASURE_STD[specialty]
    base_kind = FEE_STD[specialty][0]
    # 措施费基数与 4/5 一致：人工费 或 人工费+机械费
    base = unit_res["p11"] if base_kind == "人工费" else money(unit_res["p11"] + unit_res["p31"])
    m1 = money(base * D(m[0]) / 100)      # 2.1 安全生产措施费
    m2 = money(base * D(m[1]) / 100)      # 2.2 文明施工费
    m3 = money(base * D(m[2]) / 100)      # 2.3 环境保护费
    m4 = money(base * D(m[3]) / 100)      # 2.4 临时设施费
    M = money(m1 + m2 + m3 + m4)
    A = unit_res["amount"]                # 1 分部分项工程费合计
    zh = money(other.get("暂列金额", 0))
    zyg = money(other.get("专业工程暂估价", 0))
    jrg = money(other.get("计日工", 0))
    zcb = money(other.get("总承包服务费", 0))
    qta = money(other.get("其他", 0))
    O = money(zh + zyg + jrg + zcb + qta)
    if tax_method == "一般计税":
        vat_rate = D(VAT["一般计税"][0])
        vat_name = "增值税"
    else:
        vat_rate = D(VAT["简易计税"][location])
        vat_name = "增值税(含附加税)"
    taxable = money(A + M + O - zyg)      # 专业工程暂估价已含增值税，扣除
    V = money(taxable * vat_rate / 100)
    total = money(A + M + O + V)
    rows = [
        ("1", "分部分项工程费合计", "∑(清单工程量×综合单价)", str(A)),
        ("1.1", "其中：人工费", "∑(工日消耗量×人工单价)", str(unit_res["p11"])),
        ("1.2", "其中：人工费调整", "∑[工日×单价×(人工价格指数-1)]", str(unit_res["p12"])),
        ("1.3", "其中：材料费", "∑(材料消耗量×材料单价)", str(unit_res["p2"])),
        ("1.4", "其中：机械费", "∑(机械台班消耗量×台班单价)", str(unit_res["p31"])),
        ("2", "措施项目费合计", "(2.1)+(2.2)+(2.3)+(2.4)", str(M)),
        ("2.1", "其中：安全生产措施费", "基数×%s%%" % m[0], str(m1)),
        ("2.2", "其中：文明施工费", "基数×%s%%" % m[1], str(m2)),
        ("2.3", "其中：环境保护费", "基数×%s%%" % m[2], str(m3)),
        ("2.4", "其中：临时设施费", "基数×%s%%" % m[3], str(m4)),
        ("3", "其他项目费合计", "∑其他项目费", str(O)),
        ("3.1", "其中：暂列金额", "", str(zh)),
        ("3.2", "其中：专业工程暂估价", "已含增值税，计税时扣除", str(zyg)),
        ("3.3", "其中：计日工", "", str(jrg)),
        ("3.4", "其中：总承包服务费", "", str(zcb)),
        ("3.5", "其中：合同约定的其他项目", "", str(qta)),
        ("4", vat_name, "[(1)+(2)+(3)-(3.2)]×%s%% = %s×%s%%"
         % (vat_rate, taxable, vat_rate), str(V)),
        ("5", "工程总造价", "(1)+(2)+(3)+(4)", str(total)),
    ]
    if show:
        print("\n[附件3 (二) 工程费用] %s，%s，%s" % (specialty, tax_method, location))
        for seq, name, formula, val in rows:
            print("  %-5s %-18s %-52s %14s" % (seq, name, formula, val))
        print("  → 工程总造价 = %s" % total)
    return {"rows": rows, "A": A, "M": M, "O": O, "V": V, "total": total,
            "m1": m1, "m2": m2, "m3": m3, "m4": m4, "taxable": taxable,
            "vat_rate": vat_rate}


def main():
    item = {"项目编码": "010101001001", "项目名称": "（样例D）平整场地",
            "计量单位": "m2", "工程量": "100", "工日": "50",
            "材料费": "10000", "机械费": "3000"}
    other = {"暂列金额": "5000"}

    print("=" * 100)
    print("样例D：2024 清单口径，建筑工程，一般计税，纳税人所在地=市区")
    u_d = unit_price(item, "建筑工程", "一般计税", "市区")
    p_d = project_cost(u_d, "建筑工程", "一般计税", "市区", other)

    print("\n" + "=" * 100)
    print("样例E：同工程量，简易计税（对比管理费×1.0217、增值税含附加税）")
    u_e = unit_price(item, "建筑工程", "简易计税", "市区")
    p_e = project_cost(u_e, "建筑工程", "简易计税", "市区", other)

    result = {
        "口径": "GB/T 50500-2024 + 赣建城镇〔2025〕50号（2026-03-01 起）",
        "样例D_一般计税": {"综合单价": {"留痕": u_d["rows"], "单价": str(u_d["unit_price"]),
                                    "合价": str(u_d["amount"])},
                       "工程费用": {"留痕": p_d["rows"], "总造价": str(p_d["total"])}},
        "样例E_简易计税": {"综合单价": {"留痕": u_e["rows"], "单价": str(u_e["unit_price"]),
                                    "合价": str(u_e["amount"])},
                       "工程费用": {"留痕": p_e["rows"], "总造价": str(p_e["total"])}},
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, default=str)
    print("\n样例D 工程总造价 = %s" % p_d["total"])
    print("样例E 工程总造价 = %s" % p_e["total"])
    print("RESULT_JSON=%s" % OUT_JSON)
    return 0


if __name__ == "__main__":
    sys.exit(main())
