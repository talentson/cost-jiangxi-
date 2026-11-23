# -*- coding: utf-8 -*-
"""Task 7 单位系数：一条可复算实测（只读真实库）。

口径（2026-11-22 复核，与阶段 4 门禁锚一致）：
  表-09「数量」列 = 每清单单位的定额单位数（含量）；
  `QuotaItem.qty` = 清单量 × 含量 = **定额单位量**；
  基价是**每定额单位**的价 ⇒ 金额 = 基价 × qty，**引擎不再除单位系数**。
  单位系数只在导入侧折算一次：含量 = 1/系数 时，定额量 = 清单量 ÷ 系数。
  （旧写法「进基价工程量 = qty ÷ 单位系数」已于 2026-11-19 证伪：
    56/56 条倍数恒等于系数，合计系统性偏小且不报错。）

实测对象：A1-1 人工平整场地（库内：单位 m2 / 单位系数 100 / 基价 238.53，即每 100 m²）。
夹具：清单量 100 m² → 定额单位量 1.00 → 金额 238.53；二次相除会得 2.39。
用法：python tools\\real\\prove_unit_factor.py   （退出码 0=PASS / 1=FAIL）
"""
import sys
from decimal import Decimal, ROUND_HALF_UP

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
from tools.engine.pricing import price_project   # noqa: E402
from tools.engine import quota_lib               # noqa: E402
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit  # noqa: E402

Q = "A1-1"
BILL_QTY = Decimal("100")          # 清单量 100 m²


def fixture(quota_qty: Decimal) -> Project:
    bill = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                    qty=BILL_QTY, price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=Q, name="", unit="", qty=quota_qty,
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="单位系数实测",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土石方", bills=[bill])])])


def q2(d: Decimal) -> Decimal:
    return d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def main():
    qi = quota_lib.lookup(Q)
    factor = Decimal(str(qi["unit_factor"] or 1))
    quota_qty = BILL_QTY / factor          # 导入侧只折算这一次
    proj = fixture(quota_qty)
    res = price_project(proj, system_id="jx-2008-2004", profession="建筑工程")

    want = q2(Decimal(qi["base"]) * quota_qty)
    twice = q2(Decimal(qi["base"]) * quota_qty / factor)
    got = res.fee.get("A1")

    print("=" * 78)
    print("库内真值：%s %s ｜ 单位=%s ｜ 单位系数=%s ｜ 基价=%s（每 %s%s）"
          % (qi["lib"], Q, qi["unit"], qi["unit_factor"], qi["base"],
             qi["unit_factor"], qi["unit"]))
    print("          人工=%s 材料=%s 机械=%s" % (qi["labor"], qi["material"], qi["machine"]))
    print("-" * 78)
    print("夹具：清单量 %s（m2）÷ 系数 %s = 定额单位量 %s ｜ 子目 %s"
          % (BILL_QTY, factor, quota_qty, Q))
    print("引擎 A1=%s ｜ 独立复算 基价×定额量=%s ｜ 若二次相除=%s"
          % (got, want, twice))
    print("子目金额未被 pricing 回填（quota.amount = %s），上层不得再乘一次系数"
          % proj.units[0].sections[0].bills[0].quotas[0].amount)
    ok = got == want and got != twice
    print("UNIT_FACTOR_PROOF=%s  qty=%s factor=%s A1=%s"
          % ("PASS" if ok else "FAIL", quota_qty, factor, got))
    print("=" * 78)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
