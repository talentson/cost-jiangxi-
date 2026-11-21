# -*- coding: utf-8 -*-
"""2008 体系恒等式：必须按**费用文件原文的总造价行**重放，不得写死字母式（先红后绿）。

缺陷（2026-11-18 计价测试独立复核报出，引擎复现确认）：
  `pricing.PriceResult.check()` 对 2008 一律用 `Σ(A..J) − K + L`，但 2004 费用文件的
  造价行公式**按专业不同**。市政建筑/市政安装/园林绿化的总造价行是
  `A+B+C+D+E+F+G+H+I − J + K`，于是：

      专业          总键   引擎 total   按原文重放   check()      后果
      建筑/装饰/安装  M      333.03    同左         0.00        正常
      市政建筑工程    L      332.16    332.16      **−279.52**  数对、判据错 → 拒出表 + 假原因
      市政安装工程    L      589.29    589.29      **−502.53**  同上
      园林绿化工程    L      607.98    607.98      **−519.46**  同上

  `total` 与原文公式重放**差 0.00**，说明数是照原文算的、是对的；不闭合的是判据本身。
  叠上「恒等式不闭合即不落表」，市政/园林**算得出数却出不了表**，stderr 还写「恒等式不闭合」，
  会把人引去查分项——**假原因比不报更坏**。

顺带证否一条说法：「2008 总键取 M 不是 K」只在建筑族成立；轨交族那一族的 `K` 原文行名就是
「总造价」。正确说法是**总键按行名现取，不得假定字母含义跨文件一致**。
"""
import os
from decimal import Decimal

import pytest

from tools.engine import fee_program as FP
from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(WS, "out", "sjms_quota.sqlite")

PROFESSIONS = ("建筑工程", "装饰工程", "安装工程",
               "市政建筑工程", "市政安装工程", "园林绿化工程")


def _project(qty: str = "100") -> Project:
    bill = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no="A1-1", name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="恒等式算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土石方", bills=[bill])])])


@pytest.mark.skipif(not os.path.exists(DB), reason="缺 out/sjms_quota.sqlite")
@pytest.mark.parametrize("profession", PROFESSIONS)
def test_identity_closes_for_every_profession(profession):
    """六个专业都必须 check()==0。市政/园林在旧写法下必红。"""
    res = price_project(_project(), system_id="jx-2008-2004", profession=profession)
    assert res.check() == Decimal("0.00"), \
        "%s 恒等式不闭合：total=%s check=%s（总键 %s）" % (
            profession, res.total(), res.check(), res.total_key)


@pytest.mark.skipif(not os.path.exists(DB), reason="缺 out/sjms_quota.sqlite")
@pytest.mark.parametrize("profession", PROFESSIONS)
def test_identity_uses_program_total_expression(profession):
    """判据的依据必须是**程序里那一行的 base 原文**，不是写死的字母式。"""
    res = price_project(_project(), system_id="jx-2008-2004", profession=profession)
    prog = FP.load_program_2004(profession, "一般计税")
    step = [s for s in prog.steps if s.code == prog.total_key][0]
    assert res.total_expr == step.base, (res.total_expr, step.base)
    assert res.total_expr.strip(), "总造价行的 base 不能为空，否则判据没有依据"


@pytest.mark.skipif(not os.path.exists(DB), reason="缺 out/sjms_quota.sqlite")
def test_municipal_total_row_is_not_the_building_formula():
    """具体锁住市政那族的公式形态：`…+H+I − J + K`，与建筑族 `…+J − K + L` 不同。

    这条是「判据真的跟着原文走」的证据：若哪天有人把 check() 改回写死字母式，这里红。
    """
    prog = FP.load_program_2004("市政建筑工程", "一般计税")
    step = [s for s in prog.steps if s.code == prog.total_key][0]
    assert prog.total_key == "L"
    for token in ("I", "J", "K"):
        assert token in step.base, step.base
    assert "- J" in step.base or "-J" in step.base, step.base


def test_unknown_profession_error_names_the_profession():
    """专业名不认识时，错误必须说「专业」，不能把问题说成「文件缺 Summary 行」。

    实测：`load_program_2004("园艺工程")` 会走到「多专业汇总.FY」兜底，而那个文件的两个
    造价行 CostCode/Output 原文都是空串 → 报「…没有 Summary 行」，把「专业名不认识」
    伪装成「文件坏」。判据：错误信息里要不含 Summary 行这句话。
    """
    with pytest.raises(FP.FeeProgramError) as ei:
        FP.load_program_2004("园艺工程", "一般计税")
    msg = str(ei.value)
    assert "专业" in msg, msg
    assert "没有 Summary 行" not in msg, msg
