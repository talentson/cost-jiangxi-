# -*- coding: utf-8 -*-
"""jx-2013-2004 的恒等式必须按 total_expr 重放（2026-11-20，文书真件抓到 D6）。

现象（文书 + 测试各自在真件上抓到）：
    19#楼走 jx-2013-2004：total=26,354.39
    total_expr='A + B + C + D + E + F + G + H + I + J - K + L'（有值）
    check() 却 = 26,354.39 → 判「恒等式不闭合」→ 出件层拒件

根因：check() 只在 `system_id == "jx-2008-2004"` 时走 total_expr 重放；
第四套落进 else 分支去求 `fee["分部分项"]` 等中文键 → 得 0 → total − 0 ≡ total。
它本来就是走 _price_2008 算的，公式同源，必须并进同一条分支。

另加一条判据自检：新增字母键体系忘了补分支时，要报「判据缺体系分支」，
不能静默算成「金额不符」——那会把一次判据缺失伪装成一个不存在的金额错误。
"""
from decimal import Decimal

import pytest

from tools.engine import fee_program
from tools.engine.pricing import PriceResult, price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project(code: str = "A6-29") -> Project:
    bill = BillItem(code="010606001001", name="钢梯", feature="", unit="t",
                    qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=code, name="钢梯子制作 踏步式", unit="t",
                                 qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0")))
    return Project(name="恒等式算例",
                   units=[Unit(name="u", sections=[Section(name="s", bills=[bill])])])


def test_2013_2004_identity_closes():
    r = price_project(_project(), system_id="jx-2013-2004", profession="金属结构制作安装工程")
    assert r.priced_quotas == 1, r.missing
    assert (r.total_expr or "").strip(), "总造价行公式应由费用文件给出"
    assert r.check() == Decimal("0.00"), (r.check(), r.total(), r.total_expr)


def test_2013_2004_identity_closes_with_labor_price():
    r = price_project(_project(), system_id="jx-2013-2004",
                      profession="金属结构制作安装工程",
                      labor_price={"tj2005": (Decimal("23.5"), Decimal("64"))})
    assert r.check() == Decimal("0.00"), (r.check(), r.total())


def test_2013_2004_total_matches_excerpt():
    """与真件同形的数（单条夹具）：A=5,246.48、total=6,938.11；接人工 64 后 total=8,634.87。"""
    r = price_project(_project(), system_id="jx-2013-2004", profession="金属结构制作安装工程")
    assert r.fee["A"] == Decimal("5246.48")
    assert r.total() == Decimal("6938.11")
    r64 = price_project(_project(), system_id="jx-2013-2004",
                        profession="金属结构制作安装工程",
                        labor_price={"tj2005": (Decimal("23.5"), Decimal("64"))})
    assert r64.fee["A"] == Decimal("6529.52")
    assert r64.total() == Decimal("8634.87")


def test_check_reports_missing_branch_instead_of_false_mismatch():
    """新增字母键体系忘了补 check() 分支 → 报「判据缺体系分支」，不报金额不符。"""
    r = PriceResult(profession="建筑工程", system_id="jx-未来-字母键", total_key="M")
    r.fee = {"A": Decimal("100.00"), "M": Decimal("100.00")}
    with pytest.raises(fee_program.FeeProgramError) as ei:
        r.check()
    assert "判据缺体系分支" in str(ei.value)
