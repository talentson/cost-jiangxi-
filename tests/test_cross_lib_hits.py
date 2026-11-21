# -*- coding: utf-8 -*-
"""跨库取价必须披露（Chief 2026-11-19 定：加在状态/报告层，不动金额）。

背景：`_price_2008` 选库 = `PROFESSION_LIB[profession]`，但取价走
`_lookup_quota_with_fallback`——主库查不到会**按序试全部 5 个库**。
于是「该专业自己的库没有这条定额」会被静默用别的库补上：金额照出、无人报错，
正是「禁止跨套借价」那条红线的形态。

要守的三件事：
  ① 命中库 ≠ 映射库 → 必须在 `cross_lib_hits` 里留一条（清单编码/定额号/映射库/命中库）；
  ② 命中库 == 映射库 → 不留（否则每次组价都满屏「跨库」，等于没披露）；
  ③ 金额不受影响：`labor/material/machine` 与 `fee` 一个百分点都不许因为这条披露而变。
"""
from decimal import Decimal

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project(quota_no: str, qty: str = "10") -> Project:
    bill = BillItem(code="010101001001", name="挖一般土方", feature="", unit="m3",
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="跨库披露算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土石方", bills=[bill])])])


A11 = "A1-1"          # tj2005：人工平整场地，单位系数 100，基价 238.53
A629 = "A6-29"        # tj2005：钢梯，系数 1，基价 5246.48


def test_same_lib_hit_is_not_disclosed():
    """建筑专业 + 建筑库的编号：映射库就是命中库，不得出现 cross_lib_hits。"""
    res = price_project(_project(A629), system_id="jx-2008-2004", profession="建筑工程")
    assert res.cross_lib_hits == [], res.cross_lib_hits


def test_cross_lib_hit_is_disclosed():
    """桩基专业映射到 tj2005，但编号只在别的库有 → 必须留一条跨库记录。

    用不存在的映射库来构造：临时把 PROFESSION_LIB 的桩基指向一个空库名，
    编号则从真实库命中 —— 模拟「该专业自己的库没有这条定额」。
    """
    from tools.engine import pricing

    old = dict(pricing.PROFESSION_LIB)
    pricing.PROFESSION_LIB["桩基工程"] = "sz2006"     # 市政库：没有 A6-29
    try:
        res = price_project(_project(A629), system_id="jx-2008-2004", profession="桩基工程")
    finally:
        pricing.PROFESSION_LIB.clear()
        pricing.PROFESSION_LIB.update(old)

    # 2026-11-19 判据变更：A6 系归属 tj2005，命中归属库 ⇒ **分册命中**，不再算跨库借价。
    assert res.missing == [], res.missing
    assert res.cross_lib_hits == [], res.cross_lib_hits
    assert len(res.series_hits) == 1, res.series_hits
    bill_code, quota_no, mapped, hit = res.series_hits[0]
    assert bill_code == "010101001001"
    assert quota_no == A629
    assert mapped == "sz2006"
    assert hit == "tj2005"


def _force_cross_lib(profession: str = "建筑工程"):
    """把某专业映射到市政库，同时保证建筑库仍在 fallback 名单里。

    `_backfill_libs` 的候选来自 `PROFESSION_LIB.values()`——若直接把建筑改成市政，
    `tj2005` 就从名单里消失，结果不是「跨库命中」而是「查不到」。第一版这么错过一次。
    """
    from tools.engine import pricing

    old = dict(pricing.PROFESSION_LIB)
    pricing.PROFESSION_LIB[profession] = "sz2006"
    pricing.PROFESSION_LIB["__保底__"] = "tj2005"
    return old


def test_disclosure_does_not_change_money():
    """披露只进状态层：**同一个专业**，正常映射与强制跨库命中的金额必须逐项相等。

    （不能拿两个专业比：2004 费用程序按专业取，桩基与建筑的费率本就不同，
      那样比会把自己的测试写错。）
    """
    from tools.engine import pricing

    same = price_project(_project(A629), system_id="jx-2008-2004", profession="建筑工程")
    old = _force_cross_lib()
    try:
        cross = price_project(_project(A629), system_id="jx-2008-2004", profession="建筑工程")
    finally:
        pricing.PROFESSION_LIB.clear()
        pricing.PROFESSION_LIB.update(old)

    assert same.cross_lib_hits == [] and same.series_hits == []
    assert len(cross.series_hits) == 1              # 2026-11-19：单一归属库命中＝分册
    assert cross.cross_lib_hits == []
    assert cross.labor == same.labor
    assert cross.material == same.material
    assert cross.machine == same.machine
    assert cross.total() == same.total()
    assert cross.fee == same.fee


def test_cross_lib_note_is_single_source():
    """抬头那句话由引擎给出：无跨库为空串，有跨库能说清「映射库→命中库 N 条」。"""
    from tools.engine import pricing

    same = price_project(_project(A629), system_id="jx-2008-2004", profession="建筑工程")
    assert same.cross_lib_note() == ""

    old = _force_cross_lib()
    try:
        cross = price_project(_project(A629), system_id="jx-2008-2004", profession="建筑工程")
    finally:
        pricing.PROFESSION_LIB.clear()
        pricing.PROFESSION_LIB.update(old)

    # 单一归属库命中属「分册」，不产出「跨库取价」措辞——披露为空才是对的
    assert cross.cross_lib_note() == ""
    assert len(cross.series_hits) == 1


def test_missing_quota_is_not_a_cross_lib_hit():
    """查不到就是查不到：不进 cross_lib_hits，只进 missing（两件事不能混）。"""
    res = price_project(_project("ZZ-不存在-999"), system_id="jx-2008-2004",
                        profession="建筑工程")
    assert res.cross_lib_hits == [], res.cross_lib_hits
    assert len(res.missing) == 1
