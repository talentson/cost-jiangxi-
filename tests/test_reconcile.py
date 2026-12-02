# -*- coding: utf-8 -*-
"""样板工程全复算对账（``tools.engine.reconcile``）验收 + 四条防护回归。

## 为什么要这个任务

项目此前对外说「合盛路对账差 0.00」。那个 0.00 不是引擎独立复算出来的：它是把源表的
措施费 115,821.65 以 ``measure_override`` 覆盖进引擎之后才凑平的——本质是
「用源表数据对齐源表」。本任务要求把两个数**同时**摆出来：

- ``合计差额``   含覆盖：允许用源表值，逐项差额绝对值之和；
- ``全复算差额`` 不覆盖：只统计 ``source == "computed"`` 的互斥项差额。

并逐项标出 ``source``，使「引用源表」在任何报表里都不会被误读成「引擎复算一致」。

## 实测数（2026-12-02，``./.venv/Scripts/python.exe`` Python 3.12.15）

2017 口径 / 一般计税 / 税率覆盖 9% / ``bill_includes_manage=True``::

    含覆盖  措施费 115,821.65*(copied) 规费 217,391.32  税前 9,416,408.15
            税金 847,476.73           合计 10,263,884.88        → 合计差额 0.00
    全复算  措施费 134,530.40           规费 217,391.32  税前 9,435,116.90
            税金 849,160.52            合计 10,284,277.42
            → 全复算差额 18,708.75（措施费一项），工程造价差额 20,392.54（含税金放大）

两个差额都不许为了好看去调参：全复算差额就是 18,708.75。
"""
from __future__ import annotations

import copy

import pytest

from tests.fixtures_heshenglu import HESHENGLU_PROJECT, HESHENGLU_TARGET

#: 断言容差（源表金额保留两位小数，允许分位舍入）
TOL = 0.02


# ============================================================ 核心对账


def test_reconcile_reproduces_heshenglu():
    """含覆盖对账必须复现源表：合计差额 0.00，且存在「引用源表」项。"""
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT,
                  {"规费": 217391.32, "税前": 9416408.15, "税金": 847476.73})
    assert r["合计差额"] == pytest.approx(0.0, abs=TOL)
    assert any(x["source"] == "copied_from_source" for x in r["各项"])  # 措施费为引用
    assert r["引用项数"] >= 1


def test_measure_fee_is_copied_and_others_computed():
    """逐项来源：措施费=引用源表；规费/税前/税金=引擎算得。"""
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT, HESHENGLU_TARGET)
    by = {x["项"]: x for x in r["各项"]}

    assert by["措施费"]["source"] == "copied_from_source"
    assert by["措施费"]["算得"] == pytest.approx(115821.65, abs=TOL)
    for name in ("分部分项", "规费", "税前工程造价", "税金", "费用合计"):
        assert by[name]["source"] == "computed", name

    # 含覆盖下每一项目标都被对上（这就是那个「0.00」）
    assert r["合计差额"] == pytest.approx(0.0, abs=TOL)


def test_full_recompute_gap_is_not_zero():
    """本任务要暴露的事实：全复算差额不是 0，而是措施费那一笔 18,708.75。"""
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT, HESHENGLU_TARGET)
    assert r["全复算差额"] == pytest.approx(18708.75, abs=TOL)
    assert r["全复算差额"] > 1000          # 不是舍入误差，是口径差
    # 含覆盖的 0.00 与全复算的 18,708.75 必须同时出现在同一个返回里
    assert r["合计差额"] == pytest.approx(0.0, abs=TOL)


def test_full_recompute_detail_exposes_engine_measure_fee():
    """全复算明细要能直接看到引擎自己算的措施费 134,530.40。"""
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT, HESHENGLU_TARGET)
    by = {x["项"]: x for x in r["全复算各项"]}

    assert by["措施费"]["算得"] == pytest.approx(134530.40, abs=TOL)
    assert by["措施费"]["source"] == "computed"
    assert by["措施费"]["差额"] == pytest.approx(18708.75, abs=TOL)
    assert by["税金"]["算得"] == pytest.approx(849160.52, abs=TOL)
    assert by["费用合计"]["算得"] == pytest.approx(10284277.42, abs=TOL)
    # 汇总层级全程 computed，没有一处借用源表
    assert all(x["source"] == "computed" for x in r["全复算各项"])


def test_full_recompute_project_total_gap():
    """工程造价层面的诚实差额：10,284,277.42 − 10,263,884.88 = 20,392.54。"""
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT, HESHENGLU_TARGET)
    assert r["全复算工程造价差额"] == pytest.approx(20392.54, abs=TOL)


def test_sources_are_only_two_values():
    """source 只允许两个取值，不许出现第三种模糊说法。"""
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT, HESHENGLU_TARGET)
    allowed = {"computed", "copied_from_source"}
    assert {x["source"] for x in r["各项"]} <= allowed
    assert {x["source"] for x in r["全复算各项"]} <= allowed


def test_rows_carry_the_five_agreed_fields():
    """各项行结构按裁定：项 / 算得 / 目标 / 差额 / source。"""
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT, HESHENGLU_TARGET)
    for row in r["各项"]:
        assert set(row) == {"项", "算得", "目标", "差额", "source"}
        if row["目标"] is None:
            assert row["差额"] is None          # 源表未给值 → 未对账，不是差 0
        else:
            assert row["差额"] == pytest.approx(row["算得"] - row["目标"], abs=0.005)


def test_partial_target_still_exposes_the_copied_item():
    """目标只给三项时，被引用的措施费仍须出现在表里（否则污染源看不见）。"""
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT,
                  {"规费": 217391.32, "税前": 9416408.15, "税金": 847476.73})
    by = {x["项"]: x for x in r["各项"]}

    assert "措施费" in by
    assert by["措施费"]["source"] == "copied_from_source"
    assert by["措施费"]["算得"] == pytest.approx(115821.65, abs=TOL)
    assert by["措施费"]["目标"] is None and by["措施费"]["差额"] is None
    # 缺目标值时结论不许写「一致」，只能写「无法评估」
    assert "无法评估" in r["结论"]


def test_without_override_there_is_no_copied_item():
    """去掉「措施费覆盖」后就是纯全复算：引用项数为 0，差额仍是 18,708.75。"""
    from tools.engine.reconcile import reconcile

    project = copy.deepcopy(HESHENGLU_PROJECT)
    project.pop("措施费覆盖")
    r = reconcile(project, HESHENGLU_TARGET)

    assert r["引用项数"] == 0
    assert not any(x["source"] == "copied_from_source" for x in r["各项"])
    assert r["全复算差额"] == pytest.approx(18708.75, abs=TOL)


def test_conclusion_states_the_caveat():
    """结论句必须把「0.00 是靠引用源表换来的」说清楚。"""
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT, HESHENGLU_TARGET)
    assert "引用源表" in r["结论"]
    assert "全复算" in r["结论"]
    assert "18,708.75" in r["结论"]


def test_unknown_target_item_is_rejected():
    """目标里出现不认识的项名 → ValueError，不许静默忽略。"""
    from tools.engine.reconcile import reconcile

    with pytest.raises(ValueError):
        reconcile(HESHENGLU_PROJECT, {"不存在的费用项": 1.0})


# ---------------------------------------------- 边缘路径：缺值一律不落 0（评审 fix 1）


def test_missing_project_total_target_is_not_zero():
    """目标缺「费用合计」→ 造价层面差额是 None（无法评估），不是 0.00。

    评审实测过：`target={"措施费": 115821.65}` 时旧实现让「全复算差额 18,708.75」
    与「造价层面差 0.00」同句并列，读者会以为造价已经平了 —— 违背「缺值不落 0」。
    """
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT, {"措施费": 115821.65})

    assert r["全复算工程造价差额"] is None
    assert "工程造价层面差" not in r["结论"]      # 不许出现「造价层面差 …」这个句式
    assert "差 0.00" not in r["结论"]
    assert "无法评估" in r["结论"]
    # 主链路的那个差额不许被这次修复动到
    assert r["全复算差额"] == pytest.approx(18708.75, abs=TOL)


def test_none_target_value_is_treated_as_missing():
    """target 值给 None → 按「未对账」处理，不许当 0 造出 11 万假差额。"""
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT, {"措施费": None})
    by = {x["项"]: x for x in r["各项"]}

    assert by["措施费"]["目标"] is None
    assert by["措施费"]["差额"] is None                    # 不是 115,821.65
    assert by["措施费"]["算得"] == pytest.approx(115821.65, abs=TOL)   # 引擎值照列
    assert r["合计差额"] == pytest.approx(0.0, abs=TOL)     # 不计入任何差额统计
    assert isinstance(r["合计差额"], float) and isinstance(r["全复算差额"], float)
    assert r["全复算差额"] == pytest.approx(0.0, abs=TOL)   # 措施费无目标值 → 不计入
    assert "目标值缺失" in r["结论"]


def test_target_falls_back_to_project_target():
    """不显式传 target 时回落到 project["target"]，避免「误传 project 静默只对三项」。"""
    from tools.engine.reconcile import reconcile

    assert reconcile(HESHENGLU_PROJECT)["各项"] == reconcile(
        HESHENGLU_PROJECT, HESHENGLU_TARGET)["各项"]


def test_reconcile_does_not_mutate_project():
    """对账是只读操作：传进来的 project / target 不许被改。"""
    from tools.engine.reconcile import reconcile

    project = copy.deepcopy(HESHENGLU_PROJECT)
    target = dict(HESHENGLU_TARGET)
    snapshot = copy.deepcopy(project)
    reconcile(project, target)
    assert project == snapshot
    assert target == dict(HESHENGLU_TARGET)


# ============================================================ 四条防护回归


def test_reject_empty_quota_code():
    """防护 1：空定额编号不许当成「已组价」。"""
    from tools.engine.assemble import assemble

    assert assemble({}, "")["状态"] != "OK"


def test_cross_book_same_code_not_summed():
    """防护 2：跨册同号（SZ17-3-3-23）不许把多册消耗量加起来当一份。"""
    from tools.engine.assemble import assemble

    r = assemble({"单位": "m3", "工程量": 1}, "SZ17-3-3-23")
    assert r["定额量"] < 1000, r.get("定额量")
    assert r["状态"] == "OK"


def test_unit_mismatch_rejected():
    """防护 3：清单 t 配定额 m3 必须拒绝换算，不许直接相乘。"""
    from tools.engine.assemble import assemble

    assert "无法换算" in str(assemble({"单位": "t", "工程量": 1}, "FJ17-5-17")["状态"])


def test_ratio_guard_blocks_absurd_price():
    """防护 4：信息价是定额基准价 1000 倍 → 倍数守卫拦下。"""
    from tools.engine.price_diff_table import _ratio_ok

    assert _ratio_ok(5000, 5) is False
    assert _ratio_ok(5, 5) is True
