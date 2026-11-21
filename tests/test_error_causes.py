# -*- coding: utf-8 -*-
"""体系级失败：三种病因必须机器可分（外援 D3，2026-11-19）。

出件层原来靠中文串猜病因（`"费用键" in msg` / `"映射" in msg`），
改一句文案就破判据，而且「少一条映射」会被归成「费率缺口」去补数据。

这里把病因钉在异常本身上：
  unmapped_profession  专业没配定额库映射（PROFESSION_LIB 缺键）
  mixed_system         清单/定额/费用不是一套合法组合，或工程已绑定别的体系
  rate_missing         费率文件缺源／费率表里没有该专业
  unknown_system       system_id 不在登记表（连体系都没认出来，不是三种病之一）

判据：`pricing.cause_of(exc)` 对四种异常各自返回上面的机器可读串，互不相同。
"""
from decimal import Decimal

import pytest

from tools.engine import fee_program, pricing
from tools.engine.pricing import price_project
from tools.engine.system_registry import MixedSystemError, require_system
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project() -> Project:
    bill = BillItem(code="010101001001", name="挖一般土方", feature="", unit="m3",
                    qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no="A1-130", name="", unit="", qty=Decimal("1"),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="病因分类算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土石方", bills=[bill])])])


def test_unmapped_profession_cause():
    with pytest.raises(fee_program.FeeProgramError) as ei:
        price_project(_project(), system_id="jx-2008-2004", profession="明挖工程")
    assert pricing.cause_of(ei.value) == "unmapped_profession"


def test_rate_missing_cause():
    with pytest.raises(fee_program.FeeProgramError) as ei:
        fee_program.load_rates_2017("并不存在的专业")
    assert pricing.cause_of(ei.value) == "rate_missing"


def test_mixed_system_cause():
    proj = _project()
    proj.system_id = "jx-2013-2017"
    with pytest.raises(MixedSystemError) as ei:
        price_project(proj, system_id="jx-2008-2004", profession="建筑工程")
    assert pricing.cause_of(ei.value) == "mixed_system"


def test_mixed_triple_cause():
    """真正不成立的组合：2008 清单配 2017 定额/费用（跨两层）。

    注：原先这条用的是 `GB50500-2013 + jx-2004 + jx-2004-fee`，2026-11-20 起那是
    **合法组合**（登记为第四套 `jx-2013-2004`：2013 清单 + 2004 定额），不能再当反例。
    """
    with pytest.raises(MixedSystemError) as ei:
        require_system("GB50500-2008", "jx-2017", "jx-2017-fee")
    assert pricing.cause_of(ei.value) == "mixed_system"


def test_former_mixed_triple_is_now_the_fourth_system():
    """2013 清单 + 2004 定额不再是「混用」，而是登记过的 jx-2013-2004。"""
    assert require_system("GB50500-2013", "jx-2004", "jx-2004-fee").system_id == "jx-2013-2004"


def test_unknown_system_cause():
    with pytest.raises(Exception) as ei:
        price_project(_project(), system_id="jx-9999-nope", profession="建筑工程")
    assert pricing.cause_of(ei.value) == "unknown_system"


def test_mixed_system_is_catchable_as_pricing_error():
    """出件层只 `except PricingError` 一处就能接住四类病因（Chief 2026-11-19 定）。

    原先 `MixedSystemError` 只继承 `ValueError`，`FeeProgramError` 也是各自一条线，
    于是每个调用方都得记得 `except (A, B, C)`——而「记得」正是今天反复出错的形状
    （D2 未映射专业甩栈、D3 归因错、界面 L547 补 tuple）。
    `PricingError` 保留 ValueError 血统，旧的 `except ValueError` 不受影响。
    """
    from tools.engine.errors import PricingError

    assert issubclass(MixedSystemError, PricingError)
    assert issubclass(fee_program.FeeProgramError, PricingError)
    assert issubclass(PricingError, ValueError)          # 旧 catch 不受影响
    assert not issubclass(MixedSystemError, fee_program.FeeProgramError)  # 平级，不是子类

    proj = _project()
    proj.system_id = "jx-2013-2017"
    caught = None
    try:
        price_project(proj, system_id="jx-2008-2004", profession="建筑工程")
    except PricingError as exc:                          # 只接一个根
        caught = exc
    assert caught is not None and pricing.cause_of(caught) == "mixed_system"


def test_all_four_failures_caught_by_root_alone():
    """四类病因全部能被 `except PricingError` 一个根接住——这是「不用记得」的判据。"""
    from tools.engine.errors import PricingError

    proj = _project()
    proj.system_id = "jx-2013-2017"
    calls = [
        lambda: price_project(_project(), system_id="jx-2008-2004", profession="明挖工程"),
        lambda: fee_program.load_rates_2017("并不存在的专业"),
        lambda: price_project(proj, system_id="jx-2008-2004", profession="建筑工程"),
        lambda: price_project(_project(), system_id="jx-9999-nope", profession="建筑工程"),
    ]
    caught = []
    for fn in calls:
        try:
            fn()
        except PricingError as exc:
            caught.append(pricing.cause_of(exc))
    assert caught == ["unmapped_profession", "rate_missing", "mixed_system", "unknown_system"]


def test_four_causes_are_distinct_and_never_empty():
    """四类病因的标签互不相同，且任何异常都不会返回空串（空串会被当成「第四种」）。"""
    got = {}
    proj = _project()
    proj.system_id = "jx-2013-2017"

    def cap(fn):
        try:
            fn()
        except Exception as exc:      # noqa: BLE001 - 目的就是收集异常
            return pricing.cause_of(exc)
        return "（没抛异常）"

    got["unmapped"] = cap(lambda: price_project(_project(), system_id="jx-2008-2004",
                                                profession="明挖工程"))
    got["rates"] = cap(lambda: fee_program.load_rates_2017("并不存在的专业"))
    got["mixed"] = cap(lambda: price_project(proj, system_id="jx-2008-2004",
                                             profession="建筑工程"))
    got["unknown"] = cap(lambda: price_project(_project(), system_id="jx-9999-nope",
                                               profession="建筑工程"))
    assert all(v and v != "（没抛异常）" for v in got.values()), got
    assert len(set(got.values())) == 4, got
