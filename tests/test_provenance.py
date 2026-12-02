# -*- coding: utf-8 -*-
"""全复算标记层（provenance）验收。

背景：项目曾出现过「差 0.00」——但那个 0.00 是用源表的措施费覆盖值换来的，
本质是「用源表数据对齐源表」。本层的作用是让这种取巧永远能被一眼看穿：
每个出数项都要标明是「引擎算得」还是「引用源表」。

口径（Task 2 裁定 + 第 1 轮评审修正）：
1. source 只允许 "computed" 与 "copied_from_source"，其他值 ValueError。
2. summary 的 computed占比% 按金额算，分母为 computed+copied；分母为 0 返回 0.0。
3. compute_multi 新增顶层键 "provenance"，原有顶层金额键类型与取值不变。
4. 措施费 source：measure_override is not None → copied_from_source，否则 computed。
5. 【评审 I1】下游 税前/税金/合计 增结构化 depends_on_source；summary 单列
   "含源表依赖项"，占比只算互斥项，并给 "全复算"/"引用源表项数"。
6. 【评审 I2】summary 只接受互斥项；汇总层级排除并列出，未知项名 ValueError。
"""
from __future__ import annotations

import pytest


ALLOWED = ("computed", "copied_from_source")
MUTEX = ("分部分项", "措施费", "其他项目", "规费")
DOWNSTREAM = ("税前工程造价", "税金", "费用合计")


def _units() -> list[dict]:
    return [{"单位工程": "甲", "专业": "建筑工程", "人工费": 100000.0, "分部分项": 800000.0}]


def _mutex_rows(prov: dict) -> list[dict]:
    return [prov[k] for k in MUTEX]


# ---------------------------------------------------------------- mark / summary


def test_mark_and_summary_split_sources():
    from tools.engine.provenance import mark, summary

    rows = [mark(1000, "computed"), mark(500, "copied_from_source", "措施费取源表")]
    s = summary(rows)
    assert s["computed"] == 1000 and s["copied"] == 500
    assert s["computed占比%"] == pytest.approx(66.67, abs=0.01)
    assert s["占比提示"] == ""


def test_mark_returns_amount_source_note():
    from tools.engine.provenance import mark

    row = mark(1234.5, "computed")
    assert row["金额"] == 1234.5
    assert isinstance(row["金额"], float)
    assert row["source"] == "computed"
    assert row["note"] == ""
    assert row["项"] == ""
    assert row["depends_on_source"] is False

    tagged = mark(10, "copied_from_source", "措施费取源表 853166.59", name="措施费")
    assert tagged["金额"] == 10.0
    assert tagged["source"] == "copied_from_source"
    assert tagged["note"] == "措施费取源表 853166.59"
    assert tagged["项"] == "措施费"


def test_mark_note_is_forced_to_str():
    from tools.engine.provenance import mark

    assert mark(1, "computed", None)["note"] == ""
    assert mark(1, "computed", 123)["note"] == "123"


def test_mark_none_and_zero_are_distinguishable():
    from tools.engine.provenance import mark

    none_row = mark(None, "computed")
    zero_row = mark(0.0, "computed")
    assert none_row["金额"] == 0.0 and zero_row["金额"] == 0.0
    assert none_row["原值"] is None
    assert zero_row["原值"] == 0.0
    assert none_row["原值"] is not zero_row["原值"]


@pytest.mark.parametrize("bad", ["", "COMPUTED", "source", "copied", "手动", None])
def test_mark_rejects_unknown_source(bad):
    from tools.engine.provenance import mark

    with pytest.raises(ValueError):
        mark(1.0, bad)


def test_summary_empty_does_not_divide_by_zero():
    from tools.engine.provenance import summary

    s = summary([])
    assert s["computed"] == 0.0
    assert s["copied"] == 0.0
    assert s["computed占比%"] == 0.0
    assert s["全复算"] is True


def test_summary_zero_amounts_does_not_divide_by_zero():
    from tools.engine.provenance import mark, summary

    s = summary([mark(0, "computed"), mark(0, "copied_from_source")])
    assert s["computed占比%"] == 0.0


def test_summary_is_by_amount_not_by_count():
    from tools.engine.provenance import mark, summary

    # 条数上 copied 占 2/3，金额上 copied 只占 10%，占比必须按金额给
    rows = [mark(900, "computed"), mark(50, "copied_from_source"), mark(50, "copied_from_source")]
    s = summary(rows)
    assert s["computed"] == 900
    assert s["copied"] == 100
    assert s["computed占比%"] == pytest.approx(90.0, abs=0.01)


def test_summary_all_computed_is_100():
    from tools.engine.provenance import mark, summary

    s = summary([mark(10, "computed"), mark(30, "computed")])
    assert s["computed占比%"] == 100.0
    assert s["全复算"] is True
    assert s["引用源表项数"] == 0


# ------------------------------------- 评审 I2：summary 的输入口径必须是互斥项


def test_summary_rejects_unknown_item_name():
    from tools.engine.provenance import mark, summary

    with pytest.raises(ValueError):
        summary([mark(100, "computed", name="人工费")])


def test_summary_excludes_summary_levels_without_double_counting():
    """评审 I2 实测反例：7 键全喂原来算成 2,689,408.4（同一笔钱数了四遍）。"""
    from tools.engine.fee_engine import compute_multi
    from tools.engine.provenance import summary

    res = compute_multi(_units(), measure_override=12345.0)
    prov = res["provenance"]
    s = summary(list(prov.values()))
    # 只累计互斥项：分部分项 800,000 + 措施费 12,345 + 其他 0 + 规费 16,600
    assert s["computed"] + s["copied"] == pytest.approx(
        sum(float(prov[k]["金额"]) for k in MUTEX), abs=0.01)
    assert s["computed"] + s["copied"] < float(res["费用合计"])
    # 汇总层级被排除并逐项列出，不算进占比
    assert set(s["已排除汇总层级"]) == set(DOWNSTREAM)
    # 与 I2 同一原则：依赖桶也不许把税前/税金/合计三层累加，只取最大口径一笔
    assert s["含源表依赖项"] == pytest.approx(prov["费用合计"]["金额"], abs=0.01)
    assert s["含源表依赖项"] < sum(float(prov[k]["金额"]) for k in DOWNSTREAM)
    assert set(s["源表依赖项"]) == set(DOWNSTREAM)


def test_summary_flags_unsourced_downstream_by_depends_on_source():
    from tools.engine.fee_engine import compute_multi
    from tools.engine.provenance import summary

    res = compute_multi(_units(), measure_override=12345.0)
    prov = res["provenance"]
    s = summary([prov["分部分项"], prov["措施费"], prov["规费"], prov["税前工程造价"]])
    assert s["已排除汇总层级"] == ["税前工程造价"]
    assert s["含源表依赖项"] == prov["税前工程造价"]["金额"]
    assert s["computed占比%"] < 100.0
    assert s["全复算"] is False


# ------------------------------------------------------- compute_multi provenance


def test_compute_multi_has_provenance_all_computed():
    from tools.engine.fee_engine import compute_multi

    res = compute_multi(_units())
    prov = res["provenance"]
    for key in MUTEX + DOWNSTREAM:
        assert key in prov, f"provenance 缺 {key}: {sorted(prov)}"
        assert prov[key]["source"] in ALLOWED
        assert isinstance(prov[key]["金额"], float)
        assert prov[key]["source"] == "computed", f"{key} 未覆盖时必须是引擎算得"
        assert prov[key]["depends_on_source"] is False, f"{key} 未覆盖时不得依赖源表"


def test_compute_multi_provenance_amounts_match_top_level_keys():
    from tools.engine.fee_engine import compute_multi

    res = compute_multi(_units(), other=1234.56)
    prov = res["provenance"]
    assert prov["措施费"]["金额"] == float(res["总价措施费"])
    assert prov["其他项目"]["金额"] == float(res["其他项目"])
    assert prov["规费"]["金额"] == float(res["规费"])
    assert prov["税前工程造价"]["金额"] == float(res["税前工程造价"])
    assert prov["税金"]["金额"] == float(res["税金"])
    assert prov["费用合计"]["金额"] == float(res["费用合计"])
    boq = round(sum(p["分部分项"] for p in res["分专业"]), 2)
    assert prov["分部分项"]["金额"] == pytest.approx(boq, abs=0.01)


def test_compute_multi_measure_override_marks_copied_from_source():
    from tools.engine.fee_engine import compute_multi

    res = compute_multi(_units(), measure_override=99999.0)
    prov = res["provenance"]
    assert res["措施费覆盖"] == 99999.0
    assert prov["措施费"]["source"] == "copied_from_source"
    assert prov["措施费"]["金额"] == 99999.0
    assert prov["措施费"]["note"], "引用源表必须留 note 说明来源"
    # 下游三项：值是引擎重算，但基数含源表值 → 结构化标记必须为 True
    for key in DOWNSTREAM:
        assert prov[key]["source"] == "computed", f"{key} 仍由引擎重算"
        assert prov[key]["depends_on_source"] is True, f"{key} 必须标依赖源表"
        assert "源表" in prov[key]["note"], f"{key} 需标注受源表措施费影响"


def test_zero_override_is_not_reported_as_all_computed():
    """评审 I1 最尖锐场景：源表措施费=0 覆盖掉引擎的 11,190，占比仍是 100%，绝不能叫全复算。"""
    from tools.engine.fee_engine import compute_multi
    from tools.engine.provenance import summary

    base = compute_multi(_units())
    res = compute_multi(_units(), measure_override=0.0)
    prov = res["provenance"]
    assert base["总价措施费"] > 0, "前提：引擎本来算出非零措施费"
    assert prov["措施费"]["source"] == "copied_from_source"
    assert prov["措施费"]["金额"] == 0.0
    assert "0.00" in prov["措施费"]["note"]
    for key in DOWNSTREAM:
        assert prov[key]["depends_on_source"] is True
        assert prov[key]["金额"] != base[key], f"{key} 已被源表 0 改写"
    s = summary(_mutex_rows(prov))
    assert s["全复算"] is False, "金额占比可能是 100%，但标记层必须明说不是全复算"
    assert s["引用源表项数"] == 1
    assert s["computed占比%"] == 100.0
    assert s["占比提示"], "0 金额覆盖时占比仍是 100%，必须给出提示文字"
    s_all = summary(list(prov.values()))
    assert s_all["含源表依赖项"] > 0
    assert set(s_all["已排除汇总层级"]) == set(DOWNSTREAM)


def test_compute_multi_provenance_summary_shows_copied_share():
    from tools.engine.fee_engine import compute_multi
    from tools.engine.provenance import summary

    res = compute_multi(_units(), measure_override=99999.0)
    prov = res["provenance"]
    s = summary(_mutex_rows(prov))
    assert s["copied"] == 99999.0
    assert s["computed"] == pytest.approx(prov["分部分项"]["金额"] + prov["规费"]["金额"], abs=0.01)
    assert s["含源表依赖项"] == 0.0, "只喂互斥项时没有汇总层级可依赖"
    assert 0.0 < s["computed占比%"] < 100.0
    assert s["全复算"] is False


# ------------------------------------------------- 不破坏既有顶层键（回归纪律）


def test_compute_multi_existing_keys_unchanged_in_type_and_value():
    from tools.engine.fee_engine import compute_multi

    base = compute_multi(_units())
    over = compute_multi(_units(), measure_override=99999.0)
    numeric_keys = ("总价措施费", "企业管理费", "利润", "规费", "其他项目",
                    "税前工程造价", "计税扣除", "计税基数", "税率", "税金", "费用合计")
    for res in (base, over):
        for key in numeric_keys:
            assert isinstance(res[key], (int, float)), f"{key} 类型被改动"
        assert isinstance(res["状态"], str)
        assert isinstance(res["分专业"], list)
        assert isinstance(res["provenance"], dict)
    # 覆盖只影响措施费及其下游，其余金额不变
    for key in ("企业管理费", "利润", "规费", "其他项目"):
        assert over[key] == base[key]
    assert over["总价措施费"] == 99999.0
    assert base["总价措施费"] != over["总价措施费"]
