# -*- coding: utf-8 -*-
"""Task 6 送审 vs 审定对比（审计型）：审减额带符号、审减率空值、缺项与 TOP 榜。

口径钉子（任何一条挂了都说明审计口径被改了）：
1. 审减额 = 送审 − 审定，正数=审减，负数=审增，**不许取绝对值**；
2. 送审为 0 时审减率返回 ``None``，不是 0 也不是 100；
3. 送审有审定无 → 审定记 0 + 原因「审定未列此项」；审定有送审无 → 审减额取负 + 原因「送审漏项」；
4. 金额 None → 审减额 None + 原因「金额缺失」，且不进任何合计（不猜 0）；
5. 原因永不为空；TOP 按审减额降序、审增行留着（负号是信息，不是噪音）。
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.fixtures_audit import (  # noqa: E402
    ADD_AUDIT,
    ADD_SEND,
    AUDIT_ONLY_AUDIT,
    AUDIT_ONLY_SEND,
    DEDUCT_AUDIT,
    DEDUCT_SEND,
    MIXED_AUDIT,
    MIXED_EXPECT,
    MIXED_SEND,
    MIXED_TOTAL,
    MIXED_TOTAL_IF_ABS,
    MIXED_TOTAL_IF_DROP_NEGATIVE,
    NONE_AUDIT,
    NONE_SEND,
    NORMAL_AUDIT,
    NORMAL_SEND,
    SEND_ONLY_AUDIT,
    SEND_ONLY_SEND,
)
from tools.engine.audit_compare import compare  # noqa: E402

DETAIL_KEYS = {"编码", "名称", "送审金额", "审定金额", "审减额", "审减率%", "原因"}


def _by_code(result):
    return {row["编码"]: row for row in result["明细"]}


# ---------------------------------------------------------------- Step 1 简报原样用例
def test_compare_computes_deduction():
    r = compare([{"清单编码": "A", "金额": 100}], [{"清单编码": "A", "金额": 80}])
    assert r["审减合计"] == 20
    assert r["明细"][0]["审减率%"] == pytest.approx(20.0)


# ---------------------------------------------------------------- 返回结构
def test_result_shape_keys():
    r = compare(MIXED_SEND, MIXED_AUDIT)
    assert set(r) == {
        "明细", "审减合计", "送审合计", "审定合计",
        "审增合计", "审增行数",
        "未计入合计行数", "未计入金额", "可盖章",
        "TOP", "TOP候选行数", "TOP已截断",
        "缺项统计",
    }, sorted(r)
    assert set(r["未计入金额"]) == {"送审", "审定"}
    assert set(r["缺项统计"]) == {"送审有审定无", "审定有送审无"}
    for row in r["明细"]:
        assert set(row) == DETAIL_KEYS, row


def test_empty_input_is_zero_not_crash():
    r = compare([], [])
    assert r["明细"] == [] and r["TOP"] == []
    assert r["审减合计"] == 0.0
    assert r["送审合计"] == 0.0
    assert r["审定合计"] == 0.0
    assert r["审增合计"] == 0.0
    assert r["审增行数"] == 0
    assert r["未计入合计行数"] == 0
    assert r["未计入金额"] == {"送审": 0.0, "审定": 0.0}
    assert r["可盖章"] is True
    assert r["TOP候选行数"] == 0 and r["TOP已截断"] is False
    assert r["缺项统计"] == {"送审有审定无": 0, "审定有送审无": 0}


# ---------------------------------------------------------------- 六种情形逐条实测
@pytest.mark.parametrize("code", sorted(MIXED_EXPECT))
def test_six_cases_row_by_row(code):
    row = _by_code(compare(MIXED_SEND, MIXED_AUDIT))[code]
    exp = MIXED_EXPECT[code]
    for field in ("送审金额", "审定金额", "审减额", "原因", "名称"):
        assert row[field] == exp[field], (code, field, row, exp)
    if exp["审减率%"] is None:
        assert row["审减率%"] is None, (code, row)
    else:
        assert row["审减率%"] == pytest.approx(exp["审减率%"], abs=1e-4), (code, row)


def test_normal_adjust_rows():
    r = compare(NORMAL_SEND, NORMAL_AUDIT)
    rows = _by_code(r)
    assert rows["010101001001"]["审减额"] == pytest.approx(200.00)
    assert rows["010101003001"]["审减额"] == pytest.approx(400.00)
    assert r["审减合计"] == pytest.approx(600.00)
    assert r["送审合计"] == pytest.approx(4200.00)
    assert r["审定合计"] == pytest.approx(3600.00)
    assert all(row["原因"] == "金额调整" for row in r["明细"])


def test_deduct_case_positive_and_rate():
    r = compare(DEDUCT_SEND, DEDUCT_AUDIT)
    row = r["明细"][0]
    assert row["审减额"] == pytest.approx(20.0)
    assert row["审减率%"] == pytest.approx(20.0)
    assert r["审减合计"] == pytest.approx(20.0)


def test_add_case_keeps_negative_sign():
    """审增必须留负号：审 500 → 620 是加钱 120，不是省钱 120。"""
    r = compare(ADD_SEND, ADD_AUDIT)
    row = r["明细"][0]
    assert row["审减额"] == pytest.approx(-120.00)
    assert row["审减率%"] == pytest.approx(-24.0)
    assert r["审减合计"] == pytest.approx(-120.00)
    assert r["审减合计"] < 0


# ---------------------------------------------------------------- 缺项
def test_send_only_audit_amount_zero():
    r = compare(SEND_ONLY_SEND, SEND_ONLY_AUDIT)
    row = r["明细"][0]
    assert row["编码"] == "C"
    assert row["送审金额"] == pytest.approx(800.00)
    assert row["审定金额"] == 0.0
    assert row["审减额"] == pytest.approx(800.00)
    assert row["审减率%"] == pytest.approx(100.0)
    assert row["原因"] == "审定未列此项"
    assert r["缺项统计"] == {"送审有审定无": 1, "审定有送审无": 0}


def test_audit_only_is_negative_and_rate_none():
    """审定有、送审无 = 送审漏项 = 加钱，审减额必须是负数；送审为 0 时审减率 None。"""
    r = compare(AUDIT_ONLY_SEND, AUDIT_ONLY_AUDIT)
    row = r["明细"][0]
    assert row["编码"] == "D"
    assert row["送审金额"] == 0.0
    assert row["审定金额"] == pytest.approx(450.00)
    assert row["审减额"] == pytest.approx(-450.00)
    assert row["审减率%"] is None
    assert row["审减率%"] not in (0, 100)
    assert row["原因"] == "送审漏项"
    assert r["缺项统计"] == {"送审有审定无": 0, "审定有送审无": 1}


# ---------------------------------------------------------------- 金额缺失
def test_amount_none_not_guessed():
    r = compare(NONE_SEND, NONE_AUDIT)
    row = r["明细"][0]
    assert row["送审金额"] is None
    assert row["审定金额"] == pytest.approx(900.00)
    assert row["审减额"] is None
    assert row["审减率%"] is None
    assert row["原因"] == "金额缺失"
    # 三合计同口径：审减额算不出来的行不进任何一个合计（只计已知一侧会造出对不上的暗账）
    assert r["审减合计"] == 0.0
    assert r["送审合计"] == 0.0
    assert r["审定合计"] == 0.0
    # 但排除必须留痕：低报的 900 要在「未计入金额」里看得见，否则盖章即漏账
    assert r["未计入合计行数"] == 1
    assert r["未计入金额"] == {"送审": 0.0, "审定": 900.0}
    assert r["可盖章"] is False


# ---------------------------------------------------------------- 合计与「不取绝对值」
def test_totals_balanced_and_no_abs():
    r = compare(MIXED_SEND, MIXED_AUDIT)
    assert r["审减合计"] == pytest.approx(MIXED_TOTAL["审减合计"])
    assert r["送审合计"] == pytest.approx(MIXED_TOTAL["送审合计"])
    assert r["审定合计"] == pytest.approx(MIXED_TOTAL["审定合计"])
    # Σ逐条 = 合计（口径自洽）
    assert r["审减合计"] == pytest.approx(r["送审合计"] - r["审定合计"])
    # 反向断言：取绝对值 / 丢负数行都不是本实现的结果
    assert r["审减合计"] != pytest.approx(MIXED_TOTAL_IF_ABS)
    assert r["审减合计"] != pytest.approx(MIXED_TOTAL_IF_DROP_NEGATIVE)


def test_missing_counts_in_mixed():
    r = compare(MIXED_SEND, MIXED_AUDIT)
    assert r["缺项统计"] == {"送审有审定无": 1, "审定有送审无": 1}


# ---------------------------------------------------------------- TOP 榜
def test_top_desc_and_capped_at_ten():
    send = [{"清单编码": f"K{i:02d}", "名称": f"项{i}", "金额": 1000 + i} for i in range(1, 13)]
    audit = [{"清单编码": f"K{i:02d}", "名称": f"项{i}", "金额": 1000} for i in range(1, 13)]
    r = compare(send, audit)
    top = r["TOP"]
    assert len(top) == 10
    values = [row["审减额"] for row in top]
    assert values == sorted(values, reverse=True)
    assert values[0] == pytest.approx(12.0)
    assert values[-1] == pytest.approx(3.0)
    # 榜被截了要说出来，不能让人以为「就这 10 条异常」
    assert r["TOP候选行数"] == 12
    assert r["TOP已截断"] is True


def test_top_orders_by_magnitude_and_keeps_sign():
    """审减 800 与审增 -450 都该上榜，名次按量级；字段符号一律保留。"""
    top = compare(MIXED_SEND, MIXED_AUDIT)["TOP"]
    codes = [row["编码"] for row in top]
    # 金额未知的 E 无法排序，不占榜位；审增行 D/B 留着（负号是线索）
    assert "E" not in codes
    assert "D" in codes and "B" in codes
    assert codes[:2] == ["C", "D"]
    magnitudes = [row["审减额"] if row["审减额"] >= 0 else -row["审减额"] for row in top]
    assert magnitudes == sorted(magnitudes, reverse=True)
    assert _by_code({"明细": top})["D"]["审减额"] == pytest.approx(-450.0)
    # 6 条都不为 0，未截断
    assert compare(MIXED_SEND, MIXED_AUDIT)["TOP候选行数"] == 6
    assert compare(MIXED_SEND, MIXED_AUDIT)["TOP已截断"] is False


def test_top_excludes_zero_rows():
    """0 值行不是线索：审减额 0 的行（金额未变）不进 TOP。"""
    send = [{"清单编码": "Z", "金额": 100}, {"清单编码": "A", "金额": 100}]
    audit = [{"清单编码": "Z", "金额": 100}, {"清单编码": "A", "金额": 80}]
    r = compare(send, audit)
    assert [row["编码"] for row in r["TOP"]] == ["A"]
    assert r["TOP候选行数"] == 1


def test_c2_zero_rows_do_not_push_increases_out():
    """15 行 0 值 + 2 行审增：审增必须还在榜内（评审 C2 的实景）。"""
    send = [{"清单编码": f"Z{i:02d}", "名称": f"未变{i}", "金额": 100} for i in range(15)]
    audit = [{"清单编码": f"Z{i:02d}", "名称": f"未变{i}", "金额": 100} for i in range(15)]
    send += [{"清单编码": "U1", "名称": "审增一", "金额": 100},
             {"清单编码": "U2", "名称": "审增二", "金额": 100}]
    audit += [{"清单编码": "U1", "名称": "审增一", "金额": 200},
              {"清单编码": "U2", "名称": "审增二", "金额": 200}]
    r = compare(send, audit)
    codes = [row["编码"] for row in r["TOP"]]
    assert "U1" in codes and "U2" in codes, r["TOP"]
    assert len(r["TOP"]) == 2
    assert r["TOP候选行数"] == 2
    assert r["TOP已截断"] is False
    assert [row["审减额"] for row in r["TOP"]] == pytest.approx([-100.0, -100.0])


# ---------------------------------------------------------------- C1：排除项留痕 + 盖章门禁
def test_c1_stamp_gate_blocks_when_amount_missing():
    """评审 C1 原例：明细审定列求和 980，合计只有 80，矛盾 900 必须被点名。"""
    send = [{"清单编码": "A", "金额": 100}, {"清单编码": "E", "金额": None}]
    audit = [{"清单编码": "A", "金额": 80}, {"清单编码": "E", "金额": 900}]
    r = compare(send, audit)
    detail_audit_sum = sum(row["审定金额"] for row in r["明细"] if row["审定金额"] is not None)
    assert r["审定合计"] == pytest.approx(80.0)
    assert detail_audit_sum == pytest.approx(980.0)  # 矛盾确实存在
    # 矛盾被显式交代：未计入 1 行、被排除的审定金额 900、不许盖章
    assert r["未计入合计行数"] == 1
    assert r["未计入金额"] == {"送审": 0.0, "审定": 900.0}
    assert r["可盖章"] is False
    assert r["审定合计"] + r["未计入金额"]["审定"] == pytest.approx(detail_audit_sum)


def test_c1_stampable_when_complete():
    r = compare(NORMAL_SEND + DEDUCT_SEND + ADD_SEND,
                NORMAL_AUDIT + DEDUCT_AUDIT + ADD_AUDIT)
    assert all(x["审减额"] is not None for x in r["明细"])
    assert r["未计入合计行数"] == 0
    assert r["未计入金额"] == {"送审": 0.0, "审定": 0.0}
    assert r["可盖章"] is True


def test_c1_not_included_counts_every_unknown_row():
    send = [{"清单编码": "A", "金额": 100},
            {"清单编码": "X", "金额": "待核"},
            {"清单编码": "Y", "金额": None}]
    audit = [{"清单编码": "A", "金额": 80},
             {"清单编码": "X", "金额": 50},
             {"清单编码": "Y", "金额": 70}]
    r = compare(send, audit)
    assert r["未计入合计行数"] == 2
    assert r["未计入金额"] == {"送审": 0.0, "审定": 120.0}
    assert r["可盖章"] is False
    # 合计口径与明细仍可对账：送审/审定/审减三个总数只覆盖 A 行
    assert r["审减合计"] == pytest.approx(20.0)
    assert r["送审合计"] == pytest.approx(100.0)
    assert r["审定合计"] == pytest.approx(80.0)


# ---------------------------------------------------------------- I1：审增单列
def test_i1_increase_total_and_rows():
    r = compare(MIXED_SEND, MIXED_AUDIT)
    assert r["审增行数"] == 2                      # B(-120) 与 D(-450)
    assert r["审增合计"] == pytest.approx(-570.0)  # 与审减额同号：负数=加钱
    assert -r["审增合计"] == pytest.approx(570.0)  # 要看「审增多少」取反
    # 审减合计 = 纯审减之和 + 审增合计（负数直接相加才对）
    pure_deduct = sum(row["审减额"] for row in r["明细"]
                      if row["审减额"] is not None and row["审减额"] > 0)
    assert r["审减合计"] == pytest.approx(pure_deduct + r["审增合计"])


def test_i1_no_increase_means_zero():
    r = compare(DEDUCT_SEND, DEDUCT_AUDIT)
    assert r["审增行数"] == 0
    assert r["审增合计"] == 0.0


# ---------------------------------------------------------------- 原因覆盖
def test_reason_never_empty_and_four_kinds_present():
    rows = compare(MIXED_SEND, MIXED_AUDIT)["明细"]
    reasons = {row["原因"] for row in rows}
    assert all(row["原因"] for row in rows)
    assert {"审定未列此项", "送审漏项", "金额缺失", "金额调整"} <= reasons


def test_reason_no_change_when_amount_equal():
    r = compare([{"清单编码": "A", "金额": 100}], [{"清单编码": "A", "金额": 100}])
    row = r["明细"][0]
    assert row["审减额"] == 0.0
    assert row["原因"] == "金额未变"
    assert row["审减率%"] == pytest.approx(0.0)


# ---------------------------------------------------------------- 明细完整性
def test_detail_covers_union_of_codes():
    r = compare(MIXED_SEND, MIXED_AUDIT)
    assert {row["编码"] for row in r["明细"]} == set(MIXED_EXPECT)
    assert len(r["明细"]) == len(MIXED_EXPECT)


def test_custom_key():
    send = [{"项目编码": "P1", "名称": "土方", "金额": 300}]
    audit = [{"项目编码": "P1", "名称": "土方", "金额": 240}]
    r = compare(send, audit, key="项目编码")
    assert r["明细"][0]["编码"] == "P1"
    assert r["审减合计"] == pytest.approx(60.0)


def test_duplicate_codes_are_summed_not_dropped():
    """同编码重复出现时相加：丢行等于丢钱。"""
    send = [{"清单编码": "A", "金额": 60}, {"清单编码": "A", "金额": 40}]
    audit = [{"清单编码": "A", "金额": 100}]
    r = compare(send, audit)
    assert len(r["明细"]) == 1
    assert r["送审合计"] == pytest.approx(100.0)
    assert r["审减合计"] == pytest.approx(0.0)


def test_string_and_dirty_amounts():
    send = [{"清单编码": "A", "金额": "1200.50"}, {"清单编码": "B", "金额": "待核"}]
    audit = [{"清单编码": "A", "金额": " 1000 "}, {"清单编码": "B", "金额": 500}]
    rows = _by_code(compare(send, audit))
    assert rows["A"]["审减额"] == pytest.approx(200.50)
    assert rows["B"]["审减额"] is None
    assert rows["B"]["原因"] == "金额缺失"


def test_missing_code_kept_with_flag():
    """编码缺失的行不许静默丢掉：金额留着，原因标「编码缺失」。"""
    r = compare([{"名称": "无名项", "金额": 250}], [])
    assert r["缺项统计"]["送审有审定无"] == 1
    row = [x for x in r["明细"] if x["名称"] == "无名项"][0]
    assert row["编码"] is None
    assert row["审减额"] == pytest.approx(250.0)
    assert row["原因"] == "编码缺失"
    assert r["审减合计"] == pytest.approx(250.0)
