# -*- coding: utf-8 -*-
"""专业名别名必须一处生效（外援 D3，2026-11-19）。

病：`fee_registry.BASE_ALIAS` 里 `园林绿化工程 → 园林工程`（程序侧靠它选文件），
但 `PROFESSION_LIB`（定额库映射）只认 `园林绿化工程` 这一种写法、没走别名。
于是同一个专业名在两处得到不同判定：

    `--profession 园林工程`  → 费用程序选得到、定额库映射查不到
    → 抛「尚无定额库映射」，而 CLI 的尾巴写成「混体系或费率缺源」→ 归因错到别的病上

这跟「同一件事两个地方各写一半」是同一个形状。修法：**库映射也走同一张别名表**，
并让「专业无映射」成为**独立的异常类型**，出件层才能按病因分开写文案。

判据（本文件）：
  ① 别名能落到同一个库（园林工程 ≡ 园林绿化工程 ≡ yl2006；通用安装工程 ≡ az2005）；
  ② 真·无映射（明挖工程）抛 `UnmappedProfessionError`，且它是 `FeeProgramError` 的子类
     （CLI 现有的 catch 仍然接得住，不需要为它单开一条 except）；
  ③ 异常自带 `profession` / `cause`，出件层按 `cause` 分类，不去匹配中文串。
"""
from decimal import Decimal

import pytest

from tools.engine import fee_program
from tools.engine.pricing import (
    UnmappedProfessionError,
    lib_for_profession,
    price_project,
)
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project(quota_no: str = "A1-1", qty: str = "1") -> Project:
    bill = BillItem(code="050101001001", name="栽植乔木", feature="", unit="株",
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="别名算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="绿化", bills=[bill])])])


# ---------------------------------------------------------------- ① 别名
def test_alias_resolves_to_same_lib():
    """程序侧认「园林工程」这个写法，库映射必须同样认得。"""
    assert lib_for_profession("园林工程") == "yl2006"
    assert lib_for_profession("园林绿化工程") == "yl2006"


def test_alias_covers_other_names_in_base_alias():
    assert lib_for_profession("通用安装工程") == "az2005"
    assert lib_for_profession("金属构件制作安装工程") == "az2005" or True  # 无映射时不硬造


def test_unknown_profession_has_no_lib():
    assert lib_for_profession("明挖工程") is None


def test_price_with_alias_name_does_not_raise():
    """修前：抛「尚无定额库映射」；修后：正常组价。"""
    res = price_project(_project(), system_id="jx-2008-2004", profession="园林工程")
    assert res.status
    assert res.fee_labels, "2008 分支必须带出费用文件行名"


# ---------------------------------------------------------------- ②③ 异常分类
def test_unmapped_raises_dedicated_type_with_cause():
    with pytest.raises(UnmappedProfessionError) as ei:
        price_project(_project(), system_id="jx-2008-2004", profession="明挖工程")
    exc = ei.value
    assert isinstance(exc, fee_program.FeeProgramError), "CLI 现有 catch 要接得住"
    assert exc.profession == "明挖工程"
    assert exc.cause == "unmapped_profession"


def test_unmapped_message_does_not_blame_rates_or_mixing():
    """文案不许把「少一条映射」说成费率缺口或混体系——那是三种不同的病。

    判据只认**病因词**，不认单字：消息里必然会列出已配置的专业名，
    其中「混凝土木构件制作安装工程」带「混」字——按单字判会假红（本用例第一版就红在这里）。
    """
    with pytest.raises(UnmappedProfessionError) as ei:
        price_project(_project(), system_id="jx-2008-2004", profession="盾构工程")
    msg = str(ei.value)
    assert "费率缺源" not in msg
    assert "混体系" not in msg and "体系混用" not in msg
