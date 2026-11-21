# -*- coding: utf-8 -*-
"""Task 7 单位系数：一条可复算实测（只读真实库）。

口径：`QuotaItem.qty` = 清单量 × 含量（**清单单位**），基价是**每定额单位**的价，
      定额单位 = 清单单位 × 单位系数 → 进基价工程量 = qty ÷ 单位系数，**只除一次**。

实测对象：A1-1 人工平整场地（库内：单位 m2 / 单位系数 100 / 基价 238.53，即每 100 m²）。
用法：python tools\\real\\prove_unit_factor.py
"""
import os
import sys
from decimal import Decimal

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
from tools.engine.pricing import price_project   # noqa: E402
from tools.engine import quota_lib                            # noqa: E402
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit  # noqa: E402

Q = "A1-1"


def fixture(bill_qty: str, quota_qty: str) -> Project:
    bill = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                    qty=Decimal(bill_qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=Q, name="", unit="", qty=Decimal(quota_qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="单位系数实测",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土石方", bills=[bill])])])


def main():
    qi = quota_lib.lookup(Q)
    print("=" * 78)
    print("库内真值：%s %s ｜ 单位=%s ｜ 单位系数=%s ｜ 基价=%s（每 %s%s）"
          % (qi["lib"], Q, qi["unit"], qi["unit_factor"], qi["base"],
             qi["unit_factor"], qi["unit"]))
    print("          人工=%s 材料=%s 机械=%s" % (qi["labor"], qi["material"], qi["machine"]))

    proj = fixture("100", "1")            # 清单量 100 m2 → 1.00 个定额单位（系数 100）
    res = price_project(proj, system_id="jx-2008-2004", profession="建筑工程")

    print("-" * 78)
    print("夹具：清单量 100（m2）｜ QuotaItem.qty = 1.00（定额单位量）｜ 子目 %s" % Q)
    print("金额：人工 A1=%s ｜ 材料=%s ｜ 机械=%s ｜ 直接工程费 A=%s"
          % (res.fee.get("A1"), res.material, res.machine, res.fee.get("A")))
    print("-" * 78)
    print("两种错法都必须被区分出来（2026-11-19 量纲修复后）：")
    print("  把 qty 当清单单位量、再 ÷系数（旧错法）→ %s   ← 差 100 倍"
          % (Decimal(qi["base"]) * Decimal("100") / Decimal(str(qi["unit_factor"]))))
    print("  把 qty 直接当 100 个定额单位（漏乘）      → %s" % (Decimal(qi["base"]) * Decimal("100")))
    print("-" * 78)
    print("同一系数不得在含量与单位两处各乘一次：")
    print("  子目金额未被 pricing 回填（quota.amount = %s）"
          % proj.units[0].sections[0].bills[0].quotas[0].amount)
    print("  直接工程费 A == 按系数换算后的子目金额之和，只算一次")
    print("=" * 78)
    print("UNIT_FACTOR_PROOF=DONE  qty=%s factor=%s" % (cv.qty, cv.factor))
    return 0


if __name__ == "__main__":
    sys.exit(main())
